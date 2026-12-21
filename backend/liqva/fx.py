"""Bounded local BI5 v1; output is provisional until successful exhaustion."""

from collections.abc import Iterator
from dataclasses import dataclass
from decimal import Decimal, localcontext
import hashlib
import lzma
import os
from pathlib import Path
import struct

from liqva.domain.v2 import DAY_US, Instrument, MarketType, TimeProfile, utc_us
from liqva.ingest import contained_open


@dataclass(frozen=True)
class BI5Profile:
    instrument: Instrument
    time_profile: TimeProfile
    price_scale: int
    version: str = "bi5-local-v1"
    compression: str = "lzma-alone"

    def __post_init__(self) -> None:
        if (
            not isinstance(self.instrument, Instrument)
            or self.instrument.market != MarketType.FOREX
            or self.instrument.provider != "dukascopy"  # BI5 is Dukascopy's format only
            or self.time_profile not in (TimeProfile.BI5_HOUR, TimeProfile.BI5_DAY)
            or not isinstance(self.time_profile, TimeProfile)
            or type(self.price_scale) is not int
            or not 0 <= self.price_scale <= 9
            or self.version != "bi5-local-v1"
            or self.compression != "lzma-alone"
        ):
            raise ValueError("unsupported_bi5_profile")

    @property
    def width_us(self) -> int:
        return DAY_US if self.time_profile == TimeProfile.BI5_DAY else DAY_US // 24


@dataclass(frozen=True)
class Limits:
    compressed: int = 8 * 1024 * 1024
    expanded: int = 16 * 1024 * 1024
    records: int = 65536
    batch: int = 256
    decoder_memory: int = 16 * 1024 * 1024
    duplicate_keys: int = 65536

    def __post_init__(self) -> None:
        for value, ceiling in zip(
            (
                self.compressed,
                self.expanded,
                self.records,
                self.batch,
                self.decoder_memory,
                self.duplicate_keys,
            ),
            (8 * 1024 * 1024, 16 * 1024 * 1024, 65536, 4096, 64 * 1024 * 1024, 65536),
            strict=True,
        ):
            if type(value) is not int or not 1 <= value <= ceiling:
                raise ValueError("invalid_bi5_limit")


@dataclass(frozen=True)
class QuoteRecord:
    profile: BI5Profile
    origin_us: int
    source_hash: str
    source_ordinal: int
    offset_ms: int
    time_us: int | None
    ask_units: int
    bid_units: int
    ask_size_bits: int
    bid_size_bits: int
    reasons: tuple[str, ...]

    @property
    def valid(self) -> bool:
        return not any(r not in ("duplicate", "equal_timestamp") for r in self.reasons)

    def price(self, side: str) -> Decimal:
        if side not in ("bid", "ask"):
            raise ValueError("invalid_quote_side")
        with localcontext() as ctx:
            ctx.prec = 100
            return Decimal(self.bid_units if side == "bid" else self.ask_units).scaleb(
                -self.profile.price_scale
            )

    def size(self, side: str) -> Decimal:
        if side not in ("bid", "ask"):
            raise ValueError("invalid_quote_side")
        bits = self.bid_size_bits if side == "bid" else self.ask_size_bits
        return Decimal.from_float(struct.unpack(">f", struct.pack(">I", bits))[0])

    def require(self, capability: str) -> None:
        if capability not in ("bid", "ask", "quote_size", "quote_activity"):
            raise ValueError("unsupported_quote_capability")


@dataclass(frozen=True)
class Quality:
    status: str = "not_started"
    source: str = "unknown"
    source_hash: str | None = None
    records: int = 0
    valid: int = 0
    invalid: int = 0
    crossed: int = 0
    duplicates: int = 0
    order_anomalies: int = 0
    reason: str | None = None
    coverage: str = "unknown"
    calendar: str = "unknown"


class Decoder:
    """Single-use scan. Close the iterator on early exit; batches remain provisional."""

    def __init__(self, profile: BI5Profile, origin_us: int, limits: Limits = Limits()):
        if not isinstance(profile, BI5Profile) or not isinstance(limits, Limits):
            raise ValueError("invalid_decoder_config")
        utc_us(origin_us)
        utc_us(origin_us + profile.width_us, endpoint=True)
        if origin_us % profile.width_us:
            raise ValueError("invalid_offset_origin")
        self.profile, self.origin_us, self.limits = profile, origin_us, limits
        self.quality = Quality()

    def batches(self, root: Path, relative: str) -> Iterator[tuple[QuoteRecord, ...]]:
        if self.quality.status != "not_started":
            raise ValueError("decoder_single_use")
        counts = dict(records=0, valid=0, invalid=0, crossed=0, duplicates=0, order_anomalies=0)
        source_hash = None
        self.quality = Quality(status="incomplete")

        def report(status: str, source: str, reason: str | None = None) -> None:
            self.quality = Quality(
                status,
                source,
                source_hash,
                counts["records"],
                counts["valid"],
                counts["invalid"],
                counts["crossed"],
                counts["duplicates"],
                counts["order_anomalies"],
                reason,
            )

        try:
            with contained_open(root, relative) as handle:
                if os.fstat(handle.fileno()).st_nlink != 1:
                    raise ValueError("source_hardlink")
                digest = hashlib.sha256()
                total = 0
                while chunk := handle.read(min(65536, self.limits.compressed - total + 1)):
                    total += len(chunk)
                    if total > self.limits.compressed:
                        raise ValueError("compressed_limit")
                    digest.update(chunk)
                source_hash = digest.hexdigest()
                if not total:
                    report("complete", "empty")
                    return
                handle.seek(0)
                decoder = lzma.LZMADecompressor(
                    format=lzma.FORMAT_ALONE, memlimit=self.limits.decoder_memory
                )
                second = hashlib.sha256()
                compressed = expanded = 0
                pending = b""
                batch: list[QuoteRecord] = []
                seen: set[bytes] = set()
                previous: int | None = None
                while True:
                    data = handle.read(min(65536, self.limits.compressed - compressed + 1))
                    compressed += len(data)
                    if compressed > self.limits.compressed:
                        raise ValueError("compressed_limit")
                    second.update(data)
                    if decoder.eof:
                        if data:
                            raise ValueError("trailing_data")
                        break
                    if not data:
                        raise ValueError("truncated_container")
                    while True:
                        out = decoder.decompress(
                            data, max_length=min(65536, self.limits.expanded - expanded + 1)
                        )
                        data = b""
                        expanded += len(out)
                        if expanded > self.limits.expanded:
                            raise ValueError("expanded_limit")
                        pending += out
                        while len(pending) >= 20:
                            raw, pending = pending[:20], pending[20:]
                            if counts["records"] >= self.limits.records:
                                raise ValueError("record_limit")
                            offset, ask, bid, ask_bits, bid_bits = struct.unpack(">IIIII", raw)
                            reasons = []
                            time_us = None
                            if offset * 1000 >= self.profile.width_us:
                                reasons.append("offset_outside_object")
                            else:
                                time_us = utc_us(self.origin_us + offset * 1000)
                            if not ask or not bid:
                                reasons.append("nonpositive_price")
                            if bid > ask:
                                reasons.append("crossed_quote")
                                counts["crossed"] += 1
                            for side, bits in (("ask", ask_bits), ("bid", bid_bits)):
                                size = Decimal.from_float(
                                    struct.unpack(">f", struct.pack(">I", bits))[0]
                                )
                                if not size.is_finite() or size < 0:
                                    reasons.append(side + "_invalid_size")
                            if raw in seen:
                                reasons.append("duplicate")
                                counts["duplicates"] += 1
                            else:
                                if len(seen) >= self.limits.duplicate_keys:
                                    raise ValueError("duplicate_index_limit")
                                seen.add(raw)
                            if previous is not None and offset <= previous:
                                reasons.append(
                                    "backward_offset" if offset < previous else "equal_timestamp"
                                )
                                counts["order_anomalies"] += 1
                            previous = offset
                            record = QuoteRecord(
                                self.profile,
                                self.origin_us,
                                source_hash,
                                counts["records"],
                                offset,
                                time_us,
                                ask,
                                bid,
                                ask_bits,
                                bid_bits,
                                tuple(reasons),
                            )
                            counts["records"] += 1
                            counts["valid" if record.valid else "invalid"] += 1
                            batch.append(record)
                            if len(batch) == self.limits.batch:
                                report("incomplete", "present")
                                yield tuple(batch)
                                batch.clear()
                        if decoder.eof:
                            if decoder.unused_data:
                                raise ValueError("trailing_data")
                            break
                        if decoder.needs_input:
                            break
                if pending:
                    raise ValueError("record_remainder")
                if second.hexdigest() != source_hash:
                    raise ValueError("source_changed")
                if batch:
                    report("incomplete", "present")
                    yield tuple(batch)
                report("complete", "present" if counts["records"] else "empty")
        except GeneratorExit:
            report("incomplete", "unknown", "consumer_closed")
            raise
        except Exception as error:
            report(
                "failed",
                "missing" if isinstance(error, FileNotFoundError) else "error",
                str(error)
                if isinstance(error, (ValueError, lzma.LZMAError))
                else type(error).__name__,
            )
            raise
