"""Bounded MT5 Export Ticks decoder with exact, ordered Bid/Ask facts."""

from collections.abc import Callable, Iterator
from datetime import datetime
from functools import lru_cache
import re
from typing import BinaryIO, NamedTuple

from liqva.fx_calendar import local_us
from liqva.fx_m1 import Profile

FORMAT = "mt5-ticks-csv-v1"
HEADER = b"<DATE>\t<TIME>\t<BID>\t<ASK>\t<LAST>\t<VOLUME>\t<FLAGS>"
MAX_FILE = 256 * 1024**2
MAX_ROWS = 5_000_000
MAX_LINE = 128


class Tick(NamedTuple):
    time_us: int
    ordinal: int  # zero-based file order among ticks at this millisecond
    bid: int
    ask: int
    flags: int

    @property
    def nonpositive_spread(self) -> bool:
        return self.ask <= self.bid


@lru_cache(maxsize=2)
def _pattern(digits: int) -> re.Pattern[bytes]:
    price = rb"[0-9]{1,4}\.[0-9]{%d}" % digits
    return re.compile(
        rb"([0-9]{4}\.[0-9]{2}\.[0-9]{2}\t[0-9]{2}:[0-9]{2}:[0-9]{2})"
        rb"\.([0-9]{3})\t(" + price + rb")?\t(" + price + rb")?\t\t\t([246])"
    )


@lru_cache(maxsize=1024)
def _utc_second(second: bytes, zone: str) -> int:
    # Resolve DST once per distinct second. Milliseconds do not change the fold.
    return local_us(
        datetime.fromisoformat(second.decode("ascii").replace(".", "-").replace("\t", "T")), zone
    )


def decode(
    handle: BinaryIO, profile: Profile, *, on_bytes: Callable[[bytes], None] | None = None
) -> Iterator[Tick]:
    """Stream provisional facts. Callers must exhaust the decoder before publishing."""
    header = handle.readline(MAX_LINE + 1)
    newline = b"\r\n" if header.endswith(b"\r\n") else b"\n"
    if header != HEADER + newline:
        raise ValueError("mt5_ticks_header")
    if on_bytes is not None:
        on_bytes(header)
    size = len(header)
    previous, ordinal, bid, ask = -1, 0, 0, 0
    pattern = _pattern(profile.digits)
    for number in range(2, MAX_ROWS + 3):
        raw = handle.readline(MAX_LINE + 1)
        if not raw:
            if number == 2:
                raise ValueError("mt5_ticks_empty")
            return
        size += len(raw)
        if len(raw) > MAX_LINE or size > MAX_FILE or number > MAX_ROWS + 1:
            raise ValueError("mt5_ticks_limit")
        if not raw.endswith(newline):
            raise ValueError(f"mt5_ticks_line_endings:{number}")
        row = pattern.fullmatch(raw[: -len(newline)])
        if row is None:
            raise ValueError(f"mt5_ticks_row:{number}")
        second, millis, bid_wire, ask_wire, flag_wire = row.groups()
        flags = int(flag_wire)
        if bool(bid_wire) != bool(flags & 2) or bool(ask_wire) != bool(flags & 4):
            raise ValueError(f"mt5_ticks_flags:{number}")
        if bid_wire:
            bid = int(bid_wire.replace(b".", b""))
            if not bid:
                raise ValueError(f"mt5_ticks_price:{number}")
        if ask_wire:
            ask = int(ask_wire.replace(b".", b""))
            if not ask:
                raise ValueError(f"mt5_ticks_price:{number}")
        if not bid or not ask:
            raise ValueError(f"mt5_ticks_missing_initial_side:{number}")
        try:
            stamp = _utc_second(second, profile.zone) + int(millis) * 1000
        except (ValueError, OverflowError) as exc:
            raise ValueError(f"mt5_ticks_time:{number}:{exc}") from None
        if stamp < previous:
            raise ValueError(f"mt5_ticks_time_order:{number}")
        ordinal = ordinal + 1 if stamp == previous else 0
        previous = stamp
        if on_bytes is not None:
            on_bytes(raw)
        yield Tick(stamp, ordinal, bid, ask, flags)
