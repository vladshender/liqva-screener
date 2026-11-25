"""Canonical exact facts. This module deliberately depends only on the standard library."""

from dataclasses import dataclass
from decimal import Decimal, Inexact, Rounded, localcontext
from enum import StrEnum
import re

MIN_TIME_US = 1735689600000000
MAX_TIME_US = 4102444800000000
PERP_EXCLUSION = (1794840600000000, 1794841980000000)


class Market(StrEnum):
    SPOT = "spot"
    PERP = "usd_m_perpetual"


class Feed(StrEnum):
    RAW = "raw"
    AGG = "agg"


class Profile(StrEnum):
    ARCHIVE = "vision_archive"
    FIXTURE = "synthetic_fixture"


class Coverage(StrEnum):
    COMPLETE = "complete"
    RECOVERED = "recovered"
    UNKNOWN = "unknown"
    EXCLUDED = "excluded"


def decimal_value(text: str, scale: int = 8, *, positive: bool = False) -> Decimal:
    if not isinstance(text, str) or re.fullmatch(r"-?[0-9]+(?:\.[0-9]+)?", text, re.ASCII) is None:
        raise ValueError("invalid_decimal")
    with localcontext() as context:
        context.prec = 100
        context.traps[Inexact] = True
        value = Decimal(text).quantize(Decimal(1).scaleb(-scale))
        if abs(value) >= Decimal(10) ** (38 - scale):
            raise ValueError("decimal_overflow")
        if positive and value <= 0:
            raise ValueError("nonpositive_decimal")
        return value


def integer_value(text: str, *, maximum: int = 10**38 - 1) -> int:
    if not isinstance(text, str) or re.fullmatch(r"0|[1-9][0-9]*", text, re.ASCII) is None:
        raise ValueError("invalid_integer")
    value = int(text)
    if value > maximum:
        raise ValueError("integer_overflow")
    return value


def epoch_us(text: str, precision: str, *, endpoint: bool = False) -> int:
    if precision not in ("ms", "us"):
        raise ValueError("unknown_timestamp_precision")
    value = integer_value(text, maximum=2**63 - 1) * (1000 if precision == "ms" else 1)
    if not MIN_TIME_US <= value <= MAX_TIME_US or (value == MAX_TIME_US and not endpoint):
        raise ValueError("unsupported_time")
    return value


def exact_product(left: Decimal, right: Decimal) -> Decimal:
    with localcontext() as context:
        context.prec = 100
        context.traps[Inexact] = True
        context.traps[Rounded] = True
        return decimal_value(format(left * right, "f"), 16)


@dataclass(frozen=True)
class Identity:
    market: Market
    feed: Feed
    profile: Profile
    metadata_version: str = "fixture-v1"
    normalizer_version: str = "v1"

    def __post_init__(self) -> None:
        if not isinstance(self.market, Market) or not isinstance(self.feed, Feed):
            raise ValueError("invalid_identity")
        if (
            not isinstance(self.profile, Profile)
            or not self.metadata_version
            or not self.normalizer_version
        ):
            raise ValueError("invalid_identity")


@dataclass(frozen=True)
class Trade:
    identity: Identity
    event_id: int
    time_us: int
    original_timestamp: int
    original_precision: str
    price: Decimal
    qty: Decimal
    buyer_is_maker: bool
    first_trade_id: int | None = None
    last_trade_id: int | None = None

    def __post_init__(self) -> None:
        if not isinstance(self.identity, Identity):
            raise ValueError("invalid_identity")
        if type(self.event_id) is not int or not 0 <= self.event_id < 10**38:
            raise ValueError("invalid_event_id")
        if type(self.original_timestamp) is not int or type(self.time_us) is not int:
            raise ValueError("invalid_timestamp")
        if epoch_us(str(self.original_timestamp), self.original_precision) != self.time_us:
            raise ValueError("timestamp_mismatch")
        if not isinstance(self.price, Decimal) or not isinstance(self.qty, Decimal):
            raise ValueError("decimal_required")
        decimal_value(format(self.price, "f"), positive=True)
        decimal_value(format(self.qty, "f"), positive=True)
        exact_product(self.price, self.qty)
        if type(self.buyer_is_maker) is not bool:
            raise ValueError("unknown_side")
        if self.identity.feed == Feed.RAW:
            if self.first_trade_id is not None or self.last_trade_id is not None:
                raise ValueError("raw_has_aggregate_ids")
        else:
            if type(self.first_trade_id) is not int or type(self.last_trade_id) is not int:
                raise ValueError("aggregate_ids_required")
            if not 0 <= self.first_trade_id <= self.last_trade_id < 10**38:
                raise ValueError("invalid_aggregate_ids")

    @property
    def side(self) -> str:
        return "sell" if self.buyer_is_maker else "buy"

    def semantic_payload(self) -> tuple[int, Decimal, Decimal, bool, int | None, int | None]:
        return (
            self.time_us,
            self.price,
            self.qty,
            self.buyer_is_maker,
            self.first_trade_id,
            self.last_trade_id,
        )


@dataclass(frozen=True)
class Span:
    start_us: int
    end_us: int

    def __post_init__(self) -> None:
        if type(self.start_us) is not int or type(self.end_us) is not int:
            raise ValueError("integer_time_required")
        if not MIN_TIME_US <= self.start_us < self.end_us <= MAX_TIME_US:
            raise ValueError("invalid_span")

    def overlaps(self, other: "Span") -> bool:
        return self.start_us < other.end_us and other.start_us < self.end_us

    def contains(self, time_us: int) -> bool:
        return self.start_us <= time_us < self.end_us
