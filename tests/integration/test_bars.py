from dataclasses import replace
from decimal import Decimal
import json
from pathlib import Path

import pytest

from liqva.domain import Feed, Market, PERP_EXCLUSION, Span
from liqva.domain.indicators import DAY, MINUTE, aggregate_minutes, exact_sum, resample, with_cvd
from liqva.services.bars import Bars
from liqva.storage import StorageError, series_key
from tests.integration.test_storage import changed, run, setup

START = 1794873600000000
GOLDEN = Path(__file__).resolve().parents[1] / "golden/v1"


def test_frozen_golden_bars_and_pinned_pagination(tmp_path: Path) -> None:
    store, sources, jobs = setup(tmp_path)
    expected = json.loads((GOLDEN / "expected_bars.json").read_text())
    actual = {}
    try:
        for source in sources:
            result = run(jobs, source)
            assert result["state"] == "succeeded", result
            snapshot, rows = Bars(store).read(
                series_key(source.identity), START, START + 6 * MINUTE, 60
            )
            actual[source.identity.market + ":" + source.identity.feed] = rows
            _, page = Bars(store).read(
                series_key(source.identity),
                START + 4 * MINUTE,
                START + 5 * MINUTE,
                60,
                snapshot["revision_id"],
            )
            assert page == rows[4:5]
        mapping = {
            "buy": "buy_base",
            "sell": "sell_base",
            "volume": "volume_base",
            "delta": "delta_base",
            "quote": "quote_volume",
            "cvd": "cvd_base",
        }
        spot = actual["spot:raw"]
        for row, oracle in zip(spot, expected["spot"], strict=False):
            for key, value in oracle.items():
                if key not in ("offset", "segment_offset"):
                    assert row[mapping.get(key, key)] == value, (key, row, oracle)
        assert spot[0]["segment_id"] == spot[1]["segment_id"]
        assert spot[3]["segment_id"] != spot[1]["segment_id"]
        assert spot[3]["partial_start"] is True
        for label, key in [
            ("usd_m_perpetual:raw", "perp_raw_first"),
            ("usd_m_perpetual:agg", "perp_agg_first"),
        ]:
            for field, value in expected[key].items():
                assert actual[label][0][mapping.get(field, field)] == value
        _, parent = Bars(store).read(
            series_key(sources[0].identity), START, START + 5 * MINUTE, 300
        )
        assert parent[0]["coverage"] == "unknown"
        assert all(
            parent[0][field] is None
            for field in ("volume_base", "open", "cvd_base", "execution_count")
        )
        store.heavy.acquire()
        try:
            with pytest.raises(StorageError, match="capacity_busy"):
                Bars(store).read(series_key(sources[0].identity), START, START + MINUTE, 60)
        finally:
            store.heavy.release()
    finally:
        jobs.close()
        store.close()


def test_empty_children_ohlc_precision_and_resampling() -> None:
    complete = (Span(START, START + DAY),)
    facts = [
        (START + MINUTE, 2, Decimal("102"), Decimal("0.2"), True),
        (START + MINUTE, 10, Decimal("100"), Decimal("0.1"), False),
        (START + 3 * MINUTE, 11, Decimal("99"), Decimal("0.3"), False),
    ]
    minutes = aggregate_minutes(facts, START, Feed.RAW, Market.SPOT, complete, ())
    for tf in (300, 900):
        parent = resample(minutes, tf)[0].payload()
        assert [parent[k] for k in ("open", "high", "low", "close")] == ["102", "102", "99", "99"]
        assert parent["volume_base"] == "0.60000000"
        assert parent["delta_base"] == "0.20000000"
        assert parent["delta_percent"] == "33.333333333333"
        assert parent["quote_volume"] == "60.1000000000000000"
        empty = resample(minutes, tf)[1].payload()
        assert empty["volume_base"] == "0.00000000" and empty["open"] is None
    # More than default Decimal's 28 significant digits; no unary-negation rounding.
    qty = Decimal("123456789012345678901.12345678")
    large = aggregate_minutes(
        [(START, 1, Decimal("0.00000001"), qty, True)], START, Feed.RAW, Market.SPOT, complete, ()
    )
    assert large[0].payload()["delta_base"] == "-123456789012345678901.12345678"
    with pytest.raises(ValueError, match="decimal_overflow"):
        exact_sum([Decimal("999999999999999999999999999999.99999999"), Decimal("0.00000001")])


def test_exclusion_independent_spot_and_prefix_replay() -> None:
    day = PERP_EXCLUSION[0] // DAY * DAY
    complete = (Span(day, day + DAY),)
    facts = [(day + i * MINUTE, i, Decimal("100"), Decimal("0.1"), i % 2 == 1) for i in range(1440)]
    spot = aggregate_minutes(facts, day, Feed.RAW, Market.SPOT, complete, ())
    perp = aggregate_minutes(facts, day, Feed.RAW, Market.PERP, complete, ())
    assert spot[890].eligible and not perp[890].eligible
    assert perp[912].coverage == "excluded" and perp[913].eligible
    assert resample(perp, 300)[912 // 5].coverage == "excluded"
    assert resample(perp, 900)[912 // 15].coverage == "excluded"
    full = with_cvd(perp, "pinned-scope")
    assert full[913]["cvd_base"] == "-0.10000000"
    assert full[913]["segment_id"] != full[889]["segment_id"]
    for cutoff in [1, 100, 890, 891, 913, 914, 1440]:
        assert with_cvd(perp[:cutoff], "pinned-scope") == full[:cutoff]
    manual = with_cvd(spot[60:65], "manual-scope", day + 60 * MINUTE)
    assert manual[0]["partial_start"] is False
    assert manual[0]["cvd_base"] == "0.10000000"


def test_new_snapshot_reuses_derived_files_and_keeps_old_prefix(tmp_path: Path) -> None:
    store, sources, jobs = setup(tmp_path)
    try:
        first = run(jobs, sources[0])
        _, before = Bars(store).read(series_key(sources[0].identity), START, START + 5 * MINUTE, 60)
        new = replace(
            changed(sources[0], "1,100,1,100,1794960000000000,false,true\n", day="2026-11-18"),
            complete=(),
            excluded=(),
        )
        jobs.sources[new.source_file_id] = new
        assert run(jobs, new)["state"] == "succeeded"
        _, old = Bars(store).read(
            series_key(new.identity), START, START + 5 * MINUTE, 60, first["revision_id"]
        )
        assert old == before
        snapshot, latest = Bars(store).read(series_key(new.identity), START, START + 5 * MINUTE, 60)
        assert latest[4]["cvd_base"] == old[4]["cvd_base"]
        assert latest[4]["segment_id"] != old[4]["segment_id"]  # revision is part of identity
        assert len(snapshot["partitions"]) == 2
    finally:
        jobs.close()
        store.close()
