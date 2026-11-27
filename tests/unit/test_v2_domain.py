from dataclasses import replace
from datetime import date
from decimal import Decimal, localcontext
import hashlib
import json
import os
from pathlib import Path
import subprocess
import sys

import pytest

from liqva.domain import Feed, Identity, Market, Profile
from liqva.domain.v2 import (
    EXECUTION_NUMERIC,
    INT64_MAX,
    MAX_TIME_US,
    EventKind,
    Execution,
    FeedType,
    FXQuote,
    Instrument,
    MarketType,
    NumericProfile,
    SeriesIdentity,
    SourceProfile,
    TimeProfile,
    TimeRange,
    Timestamp,
    engine_ns,
    require_execution,
    utc_us,
)
from liqva.migration import legacy_exclusions, legacy_identity

SOURCE_HASH = "a" * 64


def crypto(
    symbol: str = "BTCUSDT", market: MarketType = MarketType.SPOT, feed: FeedType = FeedType.RAW
) -> SeriesIdentity:
    return SeriesIdentity(
        Instrument.crypto(symbol, market),
        EventKind.TRADE if feed == FeedType.RAW else EventKind.AGG_TRADE,
        feed,
        SourceProfile.FIXTURE,
        TimeProfile.EPOCH_US if market == MarketType.SPOT else TimeProfile.EPOCH_MS,
        EXECUTION_NUMERIC,
        "fixture-v1",
    )


def quote_series(
    symbol: str = "EURUSD", profile: TimeProfile = TimeProfile.BI5_HOUR
) -> SeriesIdentity:
    return SeriesIdentity(
        Instrument.forex(symbol),
        EventKind.QUOTE,
        FeedType.QUOTE,
        SourceProfile.BI5,
        profile,
        NumericProfile("fx-price-v1", 3 if symbol == "USDJPY" else 5, None),
        "fixture-v1",
    )


def test_independent_identity_wire_and_event_namespaces() -> None:
    # Hand-specified contract, not serialization read back from the new implementation.
    expected = {
        "identity_version": "instrument-v2",
        "provider": "binance",
        "venue": "binance",
        "asset_class": "crypto",
        "market": "spot",
        "symbol": "BTCUSDT",
        "base_currency": "BTC",
        "quote_currency": "USDT",
        "settlement_currency": None,
    }
    instrument = Instrument.crypto("BTCUSDT", MarketType.SPOT)
    assert instrument.payload() == expected
    wire = json.dumps(expected, sort_keys=True, separators=(",", ":"), ensure_ascii=True)
    assert instrument.id == "i2_" + hashlib.sha256(wire.encode("ascii")).hexdigest()
    keys = set()
    for symbol in ("BTCUSDT", "ETHUSDT", "SOLUSDT"):
        for market in (MarketType.SPOT, MarketType.PERP):
            for feed in (FeedType.RAW, FeedType.AGG):
                series = crypto(symbol, market, feed)
                timestamp = Timestamp(
                    "1735689600000000" if market == MarketType.SPOT else "1735689600000",
                    series.time_profile,
                )
                event = Execution(
                    series,
                    timestamp,
                    9007199254740993,
                    Decimal("100"),
                    Decimal("0.1"),
                    False,
                    SOURCE_HASH,
                    1,
                    10 if feed == FeedType.AGG else None,
                    20 if feed == FeedType.AGG else None,
                )
                keys.add(event.key)
                assert event.timestamp.time_us == 1735689600000000
                assert replace(event, source_hash="b" * 64, source_ordinal=9).key == event.key
    assert len(keys) == 12
    series = crypto()
    for changes in (
        {"source_profile_version": "v2"},
        {"normalizer_version": "v3"},
        {"instrument_spec_version": "spec-v2"},
        {"numeric_profile": NumericProfile("other-v1", 8, 8)},
    ):
        assert replace(series, **changes).id != series.id


def test_stable_identity_across_process_and_hash_seed() -> None:
    root = Path(__file__).resolve().parents[2]
    script = "from tests.unit.test_v2_domain import crypto; print(crypto().id)"
    for seed in ("1", "9123"):
        env = {**os.environ, "PYTHONHASHSEED": seed, "PYTHONPATH": str(root / "backend")}
        result = subprocess.run(
            [sys.executable, "-B", "-c", script],
            cwd=root,
            env=env,
            capture_output=True,
            text=True,
            timeout=15,
            check=True,
        )
        assert result.stdout.strip() == crypto().id


@pytest.mark.parametrize(
    "changes",
    [
        {"event_id": True},
        {"event_id": -1},
        {"event_id": 10**38},
        {"price": 1.0},
        {"price": Decimal("NaN")},
        {"qty": Decimal("0")},
        {"qty": Decimal("0.000000001")},
        {"buyer_is_maker": "false"},
        {"source_ordinal": True},
        {"source_ordinal": -1},
        {"source_hash": "../input"},
        {"first_trade_id": 1},
        {"timestamp": Timestamp("0", TimeProfile.EPOCH_MS)},
    ],
)
def test_invalid_execution_facts(changes: dict[str, object]) -> None:
    event = Execution(
        crypto(),
        Timestamp("0", TimeProfile.EPOCH_US),
        1,
        Decimal("100"),
        Decimal("1"),
        False,
        SOURCE_HASH,
        0,
    )
    with pytest.raises(ValueError):
        replace(event, **changes)


@pytest.mark.parametrize(
    "symbol",
    [
        "../BTCUSDT",
        "BTC/USDT",
        "BTC\\USDT",
        "C:BTCUSDT",
        "btcUSDT",
        "",
        "BTCUSDT\x00",
        "BTCUSDT%2f..",
        "DOGEUSDT",
    ],
)
def test_unsafe_or_unqualified_instruments(symbol: str) -> None:
    with pytest.raises(ValueError):
        Instrument.crypto(symbol, MarketType.SPOT)


@pytest.mark.parametrize(
    "changes",
    [
        {"provider": "other"},
        {"venue": "otc"},
        {"base_currency": "ETH"},
        {"settlement_currency": "USDT"},
        {"market": "spot"},
        {"asset_class": "forex"},
    ],
)
def test_instrument_combinations(changes: dict[str, object]) -> None:
    with pytest.raises(ValueError):
        replace(crypto().instrument, **changes)


@pytest.mark.parametrize(
    "changes",
    [
        {"feed": FeedType.AGG},
        {"event_kind": EventKind.QUOTE},
        {"source_profile": SourceProfile.BI5},
        {"time_profile": TimeProfile.PERP_ARCHIVE},
        {"numeric_profile": NumericProfile("fx-v1", 5, None)},
        {"schema_version": "v3"},
        {"source_profile_version": "../v1"},
        {"normalizer_version": "v1/.."},
        {"instrument_spec_version": "C:\\spec"},
        {"event_kind": "trade"},
    ],
)
def test_incompatible_or_path_like_profiles(changes: dict[str, object]) -> None:
    with pytest.raises(ValueError):
        replace(crypto(), **changes)


def test_explicit_source_date_units_and_no_digit_heuristic() -> None:
    before = Timestamp("1735689599123", TimeProfile.SPOT_ARCHIVE, date(2024, 12, 31))
    after = Timestamp("1735689600123456", TimeProfile.SPOT_ARCHIVE, date(2025, 1, 1))
    perp = Timestamp("1735689600123", TimeProfile.PERP_ARCHIVE, date(2025, 1, 1))
    assert (before.time_us, before.unit, before.original) == (
        1735689599123000,
        "ms",
        "1735689599123",
    )
    assert (after.time_us, after.unit) == (1735689600123456, "us")
    assert (perp.time_us, perp.unit) == (1735689600123000, "ms")
    assert Timestamp("1735689600000", TimeProfile.EPOCH_US).time_us == 1735689600000
    assert Timestamp("1735689600000", TimeProfile.EPOCH_MS).time_us == 1735689600000000
    with pytest.raises(ValueError, match="source_day_required"):
        Timestamp("1735689600123456", TimeProfile.SPOT_ARCHIVE)
    with pytest.raises(ValueError, match="timestamp_outside_source_day"):
        Timestamp("1735689599123", TimeProfile.SPOT_ARCHIVE, date(2025, 1, 1))
    with pytest.raises(ValueError, match="unsupported_time"):
        Timestamp("1735689600123456", TimeProfile.PERP_ARCHIVE, date(2025, 1, 1))


def test_1970_2100_endpoints_and_checked_ns() -> None:
    assert Timestamp("0", TimeProfile.EPOCH_US).time_us == 0
    assert Timestamp("4102444799999999", TimeProfile.EPOCH_US).time_us == MAX_TIME_US - 1
    assert engine_ns(MAX_TIME_US - 1) == 4102444799999999000
    span = TimeRange(0, MAX_TIME_US)
    assert span.contains(0) and not span.contains(MAX_TIME_US)
    assert utc_us(MAX_TIME_US, endpoint=True) == MAX_TIME_US
    for value in (-1, MAX_TIME_US, MAX_TIME_US + 1, True, 1.0):
        with pytest.raises(ValueError):
            utc_us(value)  # type: ignore[arg-type]
    for value in (str(MAX_TIME_US), str(INT64_MAX), "-1", "01", "1.0"):
        with pytest.raises(ValueError):
            Timestamp(value, TimeProfile.EPOCH_US)
    with pytest.raises(ValueError, match="nanosecond_overflow"):
        engine_ns(INT64_MAX // 1000 + 1)
    with pytest.raises(ValueError):
        TimeRange(MAX_TIME_US, MAX_TIME_US)


@pytest.mark.parametrize(
    "scale,qty,precision",
    [
        (-1, 8, 38),
        (True, 8, 38),
        (None, None, 38),
        (39, None, 38),
        (8, -1, 38),
        (8, 8, 39),
        (30, 20, 38),
    ],
)
def test_invalid_numeric_profiles(scale: int, qty: int | None, precision: int) -> None:
    with pytest.raises(ValueError):
        NumericProfile("test-v1", scale, qty, precision)


def test_exact_scales_bounds_and_decimal_context() -> None:
    with localcontext() as ctx:
        ctx.prec = 6
        qty = EXECUTION_NUMERIC.value("123456789012345678901.12345678", quantity=True)
        price = EXECUTION_NUMERIC.value("0.00000001")
        assert EXECUTION_NUMERIC.product(price, qty) == Decimal("1234567890123.4567890112345678")
    for value in ("0.000000001", "1000000000000000000000000000000", "NaN", "1e-8", "0", "-1"):
        with pytest.raises(ValueError):
            EXECUTION_NUMERIC.value(value)
    with pytest.raises(ValueError, match="decimal_overflow"):
        EXECUTION_NUMERIC.product(Decimal("1000000000000"), Decimal("1000000000000"))


def test_fx_hour_day_quotes_and_execution_capability_boundary() -> None:
    series = quote_series()
    hour = Timestamp("3599123", TimeProfile.BI5_HOUR, date(2024, 12, 31), 1735686000000000)
    day = Timestamp("86399123", TimeProfile.BI5_DAY, date(2024, 12, 31), 1735603200000000)
    assert hour.time_us == day.time_us == 1735689599123000
    quote = FXQuote(series, hour, 110000, 110020, SOURCE_HASH, 0)
    assert quote.price("bid") == Decimal("1.10000")
    assert quote.price("ask") == Decimal("1.10020")
    assert quote.timestamp.payload()["original_precision"] == "offset_ms"
    assert not hasattr(quote, "qty") and not hasattr(quote, "buyer_is_maker")
    assert replace(quote, source_ordinal=1).key != quote.key
    assert replace(quote, source_hash="b" * 64).key != quote.key
    jpy = FXQuote(quote_series("USDJPY"), hour, 150123, 150125, SOURCE_HASH, 0)
    assert jpy.price("bid") == Decimal("150.123")
    with pytest.raises(ValueError, match="unsupported_execution_volume"):
        require_execution(quote)
    with pytest.raises(ValueError, match="unsupported_execution_volume"):
        series.numeric_profile.value("1.0", quantity=True)
    with pytest.raises(ValueError, match="unsupported_capability"):
        Execution(series, hour, 1, Decimal("1"), Decimal("1"), False, SOURCE_HASH, 0)
    with pytest.raises(ValueError, match="invalid_bid_ask"):
        replace(quote, bid_units=110021)
    with pytest.raises(ValueError):
        replace(quote, source_hash="../input")
    for offset in ("3600000", "-1"):
        with pytest.raises(ValueError):
            Timestamp(offset, TimeProfile.BI5_HOUR, date(2024, 12, 31), 1735686000000000)
    with pytest.raises(ValueError, match="invalid_offset_origin"):
        Timestamp("0", TimeProfile.BI5_HOUR, date(2024, 12, 31), 1735686000000001)


def test_legacy_mask_is_identity_profile_scoped() -> None:
    for feed in Feed:
        for profile in Profile:
            mapped = legacy_identity(Identity(Market.PERP, feed, profile))
            assert legacy_exclusions(mapped) == (TimeRange(1794840600000000, 1794841980000000),)
            for symbol in ("ETHUSDT", "SOLUSDT"):
                assert not legacy_exclusions(
                    replace(mapped, instrument=Instrument.crypto(symbol, MarketType.PERP))
                )
            assert not legacy_exclusions(replace(mapped, source_profile_version="v2"))
            assert not legacy_exclusions(replace(mapped, normalizer_version="v2"))
            assert not legacy_exclusions(replace(mapped, instrument_spec_version="new-spec-v1"))
    assert not legacy_exclusions(legacy_identity(Identity(Market.SPOT, Feed.RAW, Profile.FIXTURE)))
    assert not legacy_exclusions(crypto(market=MarketType.PERP, feed=FeedType.AGG))
