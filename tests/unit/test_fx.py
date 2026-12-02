"""Hand-packed wire fixtures; literal prices, bits, offsets and failure oracles."""

from dataclasses import replace
from decimal import Decimal, localcontext
import hashlib
import lzma
from pathlib import Path
import struct
from contextlib import contextmanager

import pytest

from liqva.domain.v2 import Instrument, MAX_TIME_US, TimeProfile
from liqva.fx import BI5Profile, Decoder, Limits
from liqva.domain.v2 import require_execution

HOUR = TimeProfile.BI5_HOUR
DAY = TimeProfile.BI5_DAY
PROFILE = BI5Profile(Instrument.forex("EURUSD"), HOUR, 5)
# offset=1ms; ask=123456, bid=123450; sizes1.5 / smallest positive subnormal.
WIRE = bytes.fromhex("00000001 0001e240 0001e23a 3fc00000 00000001")


def scan(
    tmp_path: Path,
    wire: bytes,
    *,
    profile: BI5Profile = PROFILE,
    origin: int = 0,
    limits: Limits = Limits(),
) -> tuple[Decoder, list]:
    (tmp_path / "local.bi5").write_bytes(lzma.compress(wire, format=lzma.FORMAT_ALONE))
    decoder = Decoder(profile, origin, limits)
    return decoder, [r for b in decoder.batches(tmp_path, "local.bi5") for r in b]


@pytest.mark.parametrize(
    "symbol,scale,ask,bid",
    [
        ("EURUSD", 5, "1.23456", "1.23450"),
        ("GBPUSD", 5, "1.23456", "1.23450"),
        ("USDJPY", 3, "123.456", "123.450"),
    ],
)
@pytest.mark.parametrize("origin", [0, 1764547200000000])
def test_literal_prices_and_original_bits(tmp_path, symbol, scale, ask, bid, origin):
    with localcontext() as ctx:
        ctx.prec = 2
        decoder, rows = scan(
            tmp_path, WIRE, profile=BI5Profile(Instrument.forex(symbol), HOUR, scale), origin=origin
        )
        row = rows[0]
        assert row.price("ask") == Decimal(ask)
        assert row.price("bid") == Decimal(bid)
        assert row.size("ask") == Decimal("1.5")
    assert row.time_us == origin + 1000
    assert row.ask_size_bits == 0x3FC00000
    assert row.size("bid") == Decimal.from_float(2.0**-149)
    assert row.source_ordinal == 0
    assert row.source_hash == hashlib.sha256((tmp_path / "local.bi5").read_bytes()).hexdigest()
    assert decoder.quality.status == "complete"
    assert decoder.quality.coverage == decoder.quality.calendar == "unknown"


@pytest.mark.parametrize("profile,width", [(HOUR, 3600000), (DAY, 86400000)])
def test_offset_edges(tmp_path, profile, width):
    wire = b"".join(struct.pack(">I", n) + WIRE[4:] for n in (0, width - 1, width, 0xFFFFFFFF))
    decoder, rows = scan(tmp_path, wire, profile=replace(PROFILE, time_profile=profile))
    assert [r.time_us for r in rows] == [0, (width - 1) * 1000, None, None]
    assert [r.source_ordinal for r in rows] == [0, 1, 2, 3]
    assert decoder.quality.invalid == 2


def test_hour_vs_day_explicit(tmp_path):
    wire = bytes.fromhex("0036ee80") + WIRE[4:]  # exactly1hour
    assert scan(tmp_path, wire)[1][0].time_us is None
    assert (
        scan(tmp_path, wire, profile=replace(PROFILE, time_profile=DAY))[1][0].time_us == 3600000000
    )


@pytest.mark.parametrize("batch", [1, 2, 3, 7])
def test_order_duplicates_quarantine_and_batch_invariance(tmp_path, batch):
    crossed = struct.pack(">IIIII", 2, 100, 101, 0x7F800000, 0xBF800000)
    invalid = struct.pack(">IIIII", 1, 0, 0, 0x7FC00001, 0xFF800000)
    decoder, rows = scan(
        tmp_path, WIRE * 2 + crossed + invalid + WIRE, limits=replace(Limits(), batch=batch)
    )
    assert [r.offset_ms for r in rows] == [1, 1, 2, 1, 1]
    assert [r.source_ordinal for r in rows] == list(range(5))
    assert rows[1].reasons == ("duplicate", "equal_timestamp")
    assert set(rows[2].reasons) == {"crossed_quote", "ask_invalid_size", "bid_invalid_size"}
    assert "backward_offset" in rows[3].reasons
    assert rows[2].bid_units == 101 and rows[2].ask_units == 100
    assert rows[3].ask_size_bits == 0x7FC00001
    assert decoder.quality.records == 5
    assert decoder.quality.invalid == 2
    assert decoder.quality.duplicates == 2
    assert decoder.quality.order_anomalies == 3


@pytest.mark.parametrize(
    "capability", ["volume", "delta", "cvd", "footprint", "Volume", "crypto_mask"]
)
def test_quote_capability_rejection(tmp_path, capability):
    row = scan(tmp_path, WIRE)[1][0]
    with pytest.raises(ValueError, match="unsupported_quote_capability"):
        row.require(capability)


@pytest.mark.parametrize(
    "kwargs",
    [
        dict(price_scale=True),
        dict(price_scale=-1),
        dict(time_profile=TimeProfile.EPOCH_MS),
        dict(time_profile=HOUR.value),
        dict(compression="xz"),
        dict(version="unknown"),
        dict(instrument=None),
    ],
)
def test_profile_reject(kwargs):
    with pytest.raises(ValueError):
        replace(PROFILE, **kwargs)


@pytest.mark.parametrize("origin", [-1, 1, MAX_TIME_US, True])
def test_origin_reject(origin):
    with pytest.raises(ValueError):
        Decoder(PROFILE, origin)


@pytest.mark.parametrize(
    "field,value",
    [
        ("batch", 0),
        ("records", True),
        ("compressed", -1),
        ("expanded", 16777217),
        ("decoder_memory", 67108865),
        ("duplicate_keys", 0),
    ],
)
def test_limits_reject(field, value):
    with pytest.raises(ValueError):
        replace(Limits(), **{field: value})


@pytest.mark.parametrize("kind", ["truncated", "corrupt", "remainder", "trailing", "concat", "xz"])
def test_malformed_containers_fail(tmp_path, kind):
    encoded = lzma.compress(WIRE * 4, format=lzma.FORMAT_ALONE)
    payload = {
        "truncated": encoded[:-3],
        "corrupt": b"garbage",
        "remainder": lzma.compress(WIRE + b"x", format=lzma.FORMAT_ALONE),
        "trailing": encoded + b"x",
        "concat": encoded + encoded,
        "xz": lzma.compress(WIRE),
    }[kind]
    (tmp_path / "bad").write_bytes(payload)
    decoder = Decoder(PROFILE, 0, replace(Limits(), batch=1))
    with pytest.raises((ValueError, lzma.LZMAError)):
        list(decoder.batches(tmp_path, "bad"))
    assert decoder.quality.status == "failed"
    assert decoder.quality.coverage == "unknown"


@pytest.mark.parametrize(
    "field,value",
    [
        ("compressed", 20),
        ("expanded", 39),
        ("records", 1),
        ("duplicate_keys", 1),
        ("decoder_memory", 1024),
    ],
)
def test_resource_bounds(tmp_path, field, value):
    (tmp_path / "bomb").write_bytes(
        lzma.compress(WIRE + bytes(20) + WIRE * 10000, format=lzma.FORMAT_ALONE)
    )
    decoder = Decoder(PROFILE, 0, replace(Limits(), **{field: value}))
    with pytest.raises((ValueError, lzma.LZMAError)):
        list(decoder.batches(tmp_path, "bomb"))
    assert decoder.quality.status == "failed"


def test_provisional_failure_and_close(tmp_path):
    (tmp_path / "bad").write_bytes(lzma.compress(WIRE * 2, format=lzma.FORMAT_ALONE)[:-1])
    decoder = Decoder(PROFILE, 0, replace(Limits(), batch=1))
    stream = decoder.batches(tmp_path, "bad")
    assert next(stream)[0].bid_units == 123450
    assert decoder.quality.status == "incomplete"
    with pytest.raises(ValueError, match="truncated"):
        list(stream)
    assert decoder.quality.status == "failed"
    decoder = Decoder(PROFILE, 0, replace(Limits(), batch=1))
    stream = decoder.batches(tmp_path, "bad")
    next(stream)
    stream.close()
    assert decoder.quality.status == "incomplete"
    assert decoder.quality.reason == "consumer_closed"


@pytest.mark.parametrize("raw", [b"", lzma.compress(b"", format=lzma.FORMAT_ALONE)])
def test_empty_is_not_closed(tmp_path, raw):
    (tmp_path / "empty").write_bytes(raw)
    decoder = Decoder(PROFILE, 0)
    assert list(decoder.batches(tmp_path, "empty")) == []
    assert decoder.quality.source == "empty"
    assert decoder.quality.calendar == decoder.quality.coverage == "unknown"


def test_missing_and_unsafe_path(tmp_path):
    for name in ("missing", "../outside", "https://example.com/ticks"):
        decoder = Decoder(PROFILE, 0)
        with pytest.raises((ValueError, FileNotFoundError)):
            list(decoder.batches(tmp_path, name))
        assert decoder.quality.status == "failed"
        assert decoder.quality.calendar == "unknown"


def test_single_use(tmp_path):
    decoder, _ = scan(tmp_path, WIRE)
    with pytest.raises(ValueError, match="single_use"):
        list(decoder.batches(tmp_path, "local.bi5"))


def test_batch_semantics_and_exact_limits(tmp_path):
    wire = WIRE * 5 + bytes.fromhex("00000002") + WIRE[4:]
    encoded = lzma.compress(wire, format=lzma.FORMAT_ALONE)
    expected = None
    for batch in (1, 2, 5, 4096):
        limits = Limits(
            compressed=len(encoded), expanded=len(wire), records=6, batch=batch, duplicate_keys=2
        )
        decoder, rows = scan(tmp_path, wire, limits=limits)
        if expected is None:
            expected = rows
        assert rows == expected
        assert decoder.quality.records == 6
        assert decoder.quality.status == "complete"
        with pytest.raises(ValueError, match="unsupported_execution_volume"):
            require_execution(rows[0])
        assert not hasattr(rows[0], "qty") and not hasattr(rows[0], "buyer_is_maker")


def test_source_changed_between_passes(tmp_path, monkeypatch):
    from liqva import fx

    payload = lzma.compress(WIRE, format=lzma.FORMAT_ALONE)
    changed = lzma.compress(WIRE * 2, format=lzma.FORMAT_ALONE)

    class Handle:
        def __init__(self):
            from io import BytesIO

            self.stream = BytesIO(payload)

        def read(self, n):
            return self.stream.read(n)

        def fileno(self):
            return actual.fileno()

        def seek(self, n):
            from io import BytesIO

            self.stream = BytesIO(changed)

    (tmp_path / "source").write_bytes(payload)
    with (tmp_path / "source").open("rb") as actual:

        @contextmanager
        def opened(root, name):
            yield Handle()

        monkeypatch.setattr(fx, "contained_open", opened)
        decoder = Decoder(PROFILE, 0)
        with pytest.raises(ValueError, match="source_changed"):
            list(decoder.batches(tmp_path, "source"))
    assert decoder.quality.status == "failed"


def test_hardlink_rejected(tmp_path):
    import os

    source = tmp_path / "source"
    source.write_bytes(lzma.compress(WIRE, format=lzma.FORMAT_ALONE))
    try:
        os.link(source, tmp_path / "alias")
    except OSError as error:
        pytest.skip(f"host cannot create hardlink: {error}")
    decoder = Decoder(PROFILE, 0)
    with pytest.raises(ValueError, match="source_hardlink"):
        list(decoder.batches(tmp_path, "alias"))
    assert decoder.quality.status == "failed"


def test_directory_rejected(tmp_path):
    (tmp_path / "directory").mkdir()
    decoder = Decoder(PROFILE, 0)
    with pytest.raises((ValueError, OSError)):
        list(decoder.batches(tmp_path, "directory"))
    assert decoder.quality.status == "failed"
