"""Versioned research identities and exact facts; independent of v1 storage/HTTP."""

from dataclasses import asdict, dataclass, field
from datetime import date
from decimal import Decimal, DecimalException, localcontext
from enum import StrEnum
import hashlib
import json
import re

from liqva.domain import decimal_value, integer_value

MAX_TIME_US = 4_102_444_800_000_000
DAY_US = 86_400_000_000
# Epoch-aligned UTC bar widths. Each divides a UTC day, so no bar crosses a day partition.
# Crypto only: FX bars have their own session-aware request.
BASE_TIMEFRAMES = (60, 300, 900)
NATIVE_TIMEFRAMES = (*BASE_TIMEFRAMES, 3_600, 14_400, 86_400)
# Candles of a setup that follow the calendar. The number of a month is only its name.
CALENDAR_TIMEFRAMES = FX_DAY, FX_WEEK, FX_MONTH = 86_400, 604_800, 2_592_000
INT64_MAX = 2**63 - 1
CRYPTO = {"BTCUSDT": "BTC", "ETHUSDT": "ETH", "SOLUSDT": "SOL"}
FX = {
    pair: (pair[:3], pair[3:])
    for pair in ("EURUSD", "GBPUSD", "USDJPY", "AUDUSD", "USDCAD", "USDCHF", "NZDUSD")
}


def version(value: str) -> None:
    if not isinstance(value, str) or re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9_-]{0,63}", value) is None:
        raise ValueError("invalid_version")


def digest(kind: str, payload: object) -> str:
    wire = json.dumps(payload, sort_keys=True, separators=(",", ":"), ensure_ascii=True)
    return kind + "_" + hashlib.sha256(wire.encode("ascii")).hexdigest()


def utc_us(value: int, *, endpoint: bool = False) -> int:
    if type(value) is not int or not 0 <= value <= MAX_TIME_US:
        raise ValueError("unsupported_time")
    if value == MAX_TIME_US and not endpoint:
        raise ValueError("exclusive_time_endpoint")
    return value


def engine_ns(time_us: int) -> int:
    if type(time_us) is not int or not 0 <= time_us <= INT64_MAX // 1000:
        raise ValueError("nanosecond_overflow")
    return utc_us(time_us) * 1000


@dataclass(frozen=True)
class TimeRange:
    start_us: int
    end_us: int

    def __post_init__(self) -> None:
        utc_us(self.start_us)
        utc_us(self.end_us, endpoint=True)
        if self.start_us >= self.end_us:
            raise ValueError("invalid_range")

    def contains(self, time_us: int) -> bool:
        return self.start_us <= utc_us(time_us, endpoint=True) < self.end_us


class MarketType(StrEnum):
    SPOT = "spot"
    PERP = "usd_m_perpetual"
    FOREX = "forex"


class EventKind(StrEnum):
    TRADE = "trade"
    AGG_TRADE = "agg_trade"
    QUOTE = "quote"


class FeedType(StrEnum):
    RAW = "raw"
    AGG = "agg"
    QUOTE = "quote"


class SourceProfile(StrEnum):
    ARCHIVE = "vision_archive"
    FIXTURE = "synthetic_fixture"
    BI5 = "dukascopy_bi5"


class TimeProfile(StrEnum):
    SPOT_ARCHIVE = "binance-spot-date-unit-v1"
    PERP_ARCHIVE = "binance-perp-epoch-ms-v1"
    EPOCH_MS = "fixture-epoch-ms-v1"
    EPOCH_US = "fixture-epoch-us-v1"
    BI5_HOUR = "bi5-utc-hour-offset-ms-v1"
    BI5_DAY = "bi5-utc-day-offset-ms-v1"


@dataclass(frozen=True)
class Timestamp:
    original: str
    profile: TimeProfile
    source_day: date | None = None
    origin_us: int | None = None
    time_us: int = field(init=False)
    unit: str = field(init=False)

    def __post_init__(self) -> None:
        if not isinstance(self.profile, TimeProfile):
            raise ValueError("invalid_time_profile")
        if self.source_day is not None and type(self.source_day) is not date:
            raise ValueError("invalid_source_day")
        raw = integer_value(self.original, maximum=INT64_MAX)
        day_start = (
            (self.source_day - date(1970, 1, 1)).days * DAY_US
            if self.source_day is not None
            else None
        )
        if self.profile in (TimeProfile.SPOT_ARCHIVE, TimeProfile.PERP_ARCHIVE):
            if day_start is None:
                raise ValueError("source_day_required")
        unit = "us" if self.profile == TimeProfile.EPOCH_US else "ms"
        if self.profile == TimeProfile.SPOT_ARCHIVE and self.source_day is not None:
            unit = "us" if self.source_day >= date(2025, 1, 1) else "ms"
        offset = self.profile in (TimeProfile.BI5_HOUR, TimeProfile.BI5_DAY)
        if offset:
            width = DAY_US if self.profile == TimeProfile.BI5_DAY else DAY_US // 24
            if day_start is None or self.origin_us is None:
                raise ValueError("offset_origin_required")
            utc_us(self.origin_us)
            if self.origin_us % width or not day_start <= self.origin_us < day_start + DAY_US:
                raise ValueError("invalid_offset_origin")
            if raw >= width // 1000:
                raise ValueError("offset_outside_object")
        elif self.origin_us is not None:
            raise ValueError("unexpected_offset_origin")
        value = utc_us(raw * (1000 if unit == "ms" else 1) + (self.origin_us or 0))
        if day_start is not None and not day_start <= value < day_start + DAY_US:
            raise ValueError("timestamp_outside_source_day")
        object.__setattr__(self, "time_us", value)
        object.__setattr__(self, "unit", "offset_ms" if offset else unit)

    def payload(self) -> dict[str, object]:
        return {
            "time_us": str(self.time_us),
            "original_timestamp": self.original,
            "original_precision": self.unit,
            "time_profile": self.profile.value,
            "source_day": self.source_day.isoformat() if self.source_day else None,
            "origin_us": str(self.origin_us) if self.origin_us is not None else None,
        }


@dataclass(frozen=True)
class NumericProfile:
    id: str
    price_scale: int
    qty_scale: int | None
    precision: int = 38

    def __post_init__(self) -> None:
        version(self.id)
        if type(self.precision) is not int or not 1 <= self.precision <= 38:
            raise ValueError("invalid_numeric_precision")
        scales = (
            (self.price_scale,) if self.qty_scale is None else (self.price_scale, self.qty_scale)
        )
        for scale in scales:
            if type(scale) is not int or not 0 <= scale <= self.precision:
                raise ValueError("invalid_numeric_scale")
        if self.qty_scale is not None and self.price_scale + self.qty_scale > self.precision:
            raise ValueError("invalid_product_scale")

    def value(self, text: str, *, quantity: bool = False) -> Decimal:
        scale = self.qty_scale if quantity else self.price_scale
        if scale is None:
            raise ValueError("unsupported_execution_volume")
        return self._value(text, scale)

    def _value(self, text: str, scale: int) -> Decimal:
        try:
            with localcontext() as context:
                context.prec = 100
                value = decimal_value(text, scale, positive=True)
                if value >= Decimal(10) ** (self.precision - scale):
                    raise ValueError("decimal_overflow")
                return value
        except DecimalException:
            raise ValueError("inexact_decimal") from None

    def product(self, price: Decimal, qty: Decimal) -> Decimal:
        if self.qty_scale is None:
            raise ValueError("unsupported_execution_volume")
        if not isinstance(price, Decimal) or not isinstance(qty, Decimal):
            raise ValueError("decimal_required")
        self.value(format(price, "f"))
        self.value(format(qty, "f"), quantity=True)
        with localcontext() as context:
            context.prec = 100
            return self._value(format(price * qty, "f"), self.price_scale + self.qty_scale)

    def payload(self) -> dict[str, object]:
        return {k: str(v) if type(v) is int else v for k, v in asdict(self).items()}


EXECUTION_NUMERIC = NumericProfile("decimal38-8-8-v1", 8, 8)


@dataclass(frozen=True)
class Instrument:
    provider: str
    venue: str
    asset_class: str
    market: MarketType
    symbol: str
    base_currency: str
    quote_currency: str
    settlement_currency: str | None

    def __post_init__(self) -> None:
        if not all(
            isinstance(v, str)
            for v in (
                self.provider,
                self.venue,
                self.asset_class,
                self.symbol,
                self.base_currency,
                self.quote_currency,
            )
        ):
            raise ValueError("invalid_instrument")
        if not isinstance(self.market, MarketType):
            raise ValueError("invalid_market")
        if self.asset_class == "crypto":
            valid = (
                self.provider == self.venue == "binance"
                and self.market in (MarketType.SPOT, MarketType.PERP)
                and CRYPTO.get(self.symbol) == self.base_currency
                and self.quote_currency == "USDT"
                and self.settlement_currency == ("USDT" if self.market == MarketType.PERP else None)
            )
        else:
            valid = (
                self.asset_class == "forex"
                and self.provider in ("dukascopy", "mt5")
                and self.venue == "otc"
                and self.market == MarketType.FOREX
                and FX.get(self.symbol) == (self.base_currency, self.quote_currency)
                and self.settlement_currency is None
            )
        if not valid:
            raise ValueError("unsupported_instrument")

    @classmethod
    def crypto(cls, symbol: str, market: MarketType) -> "Instrument":
        return cls(
            "binance",
            "binance",
            "crypto",
            market,
            symbol,
            CRYPTO.get(symbol, ""),
            "USDT",
            "USDT" if market == MarketType.PERP else None,
        )

    @classmethod
    def forex(cls, symbol: str, provider: str = "dukascopy") -> "Instrument":
        base, quote = FX.get(symbol, ("", ""))
        return cls(provider, "otc", "forex", MarketType.FOREX, symbol, base, quote, None)

    def payload(self) -> dict[str, object]:
        return {"identity_version": "instrument-v2", **asdict(self)}

    @property
    def id(self) -> str:
        return digest("i2", self.payload())

    @property
    def pip(self) -> Decimal:
        """The usual unit of a distance between two prices of a currency pair."""
        if self.asset_class != "forex":
            raise ValueError("instrument_without_pip")
        return Decimal("0.01") if self.quote_currency == "JPY" else Decimal("0.0001")


@dataclass(frozen=True)
class SeriesIdentity:
    instrument: Instrument
    event_kind: EventKind
    feed: FeedType
    source_profile: SourceProfile
    time_profile: TimeProfile
    numeric_profile: NumericProfile
    instrument_spec_version: str
    source_profile_version: str = "v1"
    normalizer_version: str = "v2"
    schema_version: str = "v2"

    def __post_init__(self) -> None:
        if not isinstance(self.instrument, Instrument) or not isinstance(
            self.numeric_profile, NumericProfile
        ):
            raise ValueError("invalid_identity")
        if not all(
            (
                isinstance(self.event_kind, EventKind),
                isinstance(self.feed, FeedType),
                isinstance(self.source_profile, SourceProfile),
                isinstance(self.time_profile, TimeProfile),
            )
        ):
            raise ValueError("invalid_identity")
        for value in (
            self.instrument_spec_version,
            self.source_profile_version,
            self.normalizer_version,
            self.schema_version,
        ):
            version(value)
        if self.schema_version != "v2":
            raise ValueError("unsupported_schema")
        if self.instrument.market == MarketType.FOREX:
            valid = (
                self.event_kind == EventKind.QUOTE
                and self.feed == FeedType.QUOTE
                and self.numeric_profile.qty_scale is None
                and (
                    (
                        self.source_profile == SourceProfile.BI5
                        and self.time_profile in (TimeProfile.BI5_HOUR, TimeProfile.BI5_DAY)
                    )
                    or (
                        self.source_profile == SourceProfile.FIXTURE
                        and self.time_profile == TimeProfile.EPOCH_US
                    )
                )
            )
        else:
            expected = (
                (
                    TimeProfile.SPOT_ARCHIVE
                    if self.instrument.market == MarketType.SPOT
                    else TimeProfile.PERP_ARCHIVE
                )
                if self.source_profile == SourceProfile.ARCHIVE
                else (
                    TimeProfile.EPOCH_US
                    if self.instrument.market == MarketType.SPOT
                    else TimeProfile.EPOCH_MS
                )
            )
            valid = (
                self.source_profile in (SourceProfile.ARCHIVE, SourceProfile.FIXTURE)
                and (self.event_kind, self.feed)
                in ((EventKind.TRADE, FeedType.RAW), (EventKind.AGG_TRADE, FeedType.AGG))
                and self.numeric_profile.qty_scale is not None
                and self.time_profile == expected
            )
        if not valid:
            raise ValueError("incompatible_series_profiles")

    def payload(self) -> dict[str, object]:
        return {
            "identity_version": "series-v2",
            "instrument": self.instrument.payload(),
            "event_kind": self.event_kind.value,
            "feed": self.feed.value,
            "source_profile": self.source_profile.value,
            "source_profile_version": self.source_profile_version,
            "time_profile": self.time_profile.value,
            "numeric_profile": self.numeric_profile.payload(),
            "instrument_spec_version": self.instrument_spec_version,
            "normalizer_version": self.normalizer_version,
            "schema_version": self.schema_version,
        }

    @property
    def id(self) -> str:
        return digest("s2", self.payload())


def provenance(source_hash: str, ordinal: int) -> None:
    if not isinstance(source_hash, str) or re.fullmatch(r"[0-9a-f]{64}", source_hash) is None:
        raise ValueError("invalid_source_hash")
    if type(ordinal) is not int or not 0 <= ordinal <= INT64_MAX:
        raise ValueError("invalid_source_ordinal")


@dataclass(frozen=True)
class Execution:
    series: SeriesIdentity
    timestamp: Timestamp
    event_id: int
    price: Decimal
    qty: Decimal
    buyer_is_maker: bool
    source_hash: str
    source_ordinal: int
    first_trade_id: int | None = None
    last_trade_id: int | None = None

    def __post_init__(self) -> None:
        if not isinstance(self.series, SeriesIdentity) or self.series.event_kind == EventKind.QUOTE:
            raise ValueError("unsupported_capability")
        if (
            not isinstance(self.timestamp, Timestamp)
            or self.timestamp.profile != self.series.time_profile
        ):
            raise ValueError("timestamp_profile_mismatch")
        if type(self.event_id) is not int or not 0 <= self.event_id < 10**38:
            raise ValueError("invalid_event_id")
        self.series.numeric_profile.product(self.price, self.qty)
        if type(self.buyer_is_maker) is not bool:
            raise ValueError("unknown_side")
        if self.series.feed == FeedType.RAW:
            if self.first_trade_id is not None or self.last_trade_id is not None:
                raise ValueError("raw_has_aggregate_ids")
        elif (
            type(self.first_trade_id) is not int
            or type(self.last_trade_id) is not int
            or not 0 <= self.first_trade_id <= self.last_trade_id < 10**38
        ):
            raise ValueError("invalid_aggregate_ids")
        provenance(self.source_hash, self.source_ordinal)

    @property
    def key(self) -> str:
        return digest(
            "e2",
            {
                "identity_version": "execution-v2",
                "series_id": self.series.id,
                "source_event_id": str(self.event_id),
            },
        )


@dataclass(frozen=True)
class FXQuote:
    series: SeriesIdentity
    timestamp: Timestamp
    bid_units: int
    ask_units: int
    source_hash: str
    source_ordinal: int

    def __post_init__(self) -> None:
        if not isinstance(self.series, SeriesIdentity) or self.series.event_kind != EventKind.QUOTE:
            raise ValueError("unsupported_capability")
        if (
            not isinstance(self.timestamp, Timestamp)
            or self.timestamp.profile != self.series.time_profile
        ):
            raise ValueError("timestamp_profile_mismatch")
        if (
            any(
                type(v) is not int or not 0 < v < 10**self.series.numeric_profile.precision
                for v in (self.bid_units, self.ask_units)
            )
            or self.bid_units > self.ask_units
        ):
            raise ValueError("invalid_bid_ask")
        provenance(self.source_hash, self.source_ordinal)

    def price(self, side: str) -> Decimal:
        if side not in ("bid", "ask"):
            raise ValueError("invalid_quote_side")
        with localcontext() as context:
            context.prec = 100
            return Decimal(self.bid_units if side == "bid" else self.ask_units).scaleb(
                -self.series.numeric_profile.price_scale
            )

    @property
    def key(self) -> str:
        return digest(
            "q2",
            {
                "identity_version": "quote-v2",
                "series_id": self.series.id,
                "source_hash": self.source_hash,
                "source_ordinal": str(self.source_ordinal),
            },
        )


def require_execution(event: object) -> Execution:
    if not isinstance(event, Execution):
        raise ValueError("unsupported_execution_volume")
    return event
