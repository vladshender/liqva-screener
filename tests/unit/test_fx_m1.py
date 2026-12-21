"""MT5 M1 Bid bars: decoder, time profile, broker session, append-only store, completed bars.

Synthetic data only: the repository is public and real exports never enter Git.
"""

from datetime import datetime, timedelta, timezone
from decimal import Decimal
import json
from pathlib import Path
import sqlite3

import pytest

from liqva import fx_m1
from liqva.domain import Coverage
from liqva.domain.v2 import Instrument, MarketType, TimeProfile, TimeRange
from liqva.fx import BI5Profile

EURUSD = fx_m1.Profile.mt5("EURUSD", "MetaQuotes-Demo")
MIN = fx_m1.MINUTE_US


def us(*wall: int) -> int:
    return int(datetime(*wall, tzinfo=timezone.utc).timestamp()) * 1_000_000


def row(wall: datetime, i: int = 0, *, digits: int = 5, ticks: int = 3, vol: int = 0) -> str:
    base = 103_500 + i % 11
    o, h, lo, c = base, base + 4, base - 3, base + 1

    def p(v: int) -> str:
        text = str(v).rjust(digits + 1, "0")
        return text[:-digits] + "." + text[-digits:]

    return f"{wall:%Y.%m.%d}\t{wall:%H:%M}:00\t{p(o)}\t{p(h)}\t{p(lo)}\t{p(c)}\t{ticks}\t{vol}\t12"


def csv(start: datetime, minutes: int, skip=(), *, newline: str = "\r\n", offset: int = 0) -> bytes:
    lines = [fx_m1.HEADER]
    for i in range(minutes):
        if i not in skip:
            lines.append(row(start + timedelta(minutes=i), i + offset))
    return (newline.join(lines) + newline).encode()


# Week of 2025-01-06: server Monday 00:00 EET = Sunday 22:00 UTC = 17:00 New York.
WEEK = datetime(2025, 1, 6)
WEEK_MINUTES = 5 * 1440 - 1  # broker's Friday ends at 23:58 server time


def write(tmp_path: Path, name: str, data: bytes) -> Path:
    tmp_path.mkdir(parents=True, exist_ok=True)
    path = tmp_path / name
    path.write_bytes(data)
    return path


def test_profile_identity_and_instrument():
    assert EURUSD.digits == 5 and EURUSD.zone == "Europe/Athens"
    assert EURUSD.instrument == Instrument.forex("EURUSD", "mt5")
    assert EURUSD.series_id.startswith("s2_") and len(EURUSD.series_id) == 67
    assert EURUSD.series_id != fx_m1.Profile.mt5("GBPUSD", "MetaQuotes-Demo").series_id
    assert fx_m1.Profile.mt5("USDJPY", "MetaQuotes-Demo").digits == 3
    for bad in (("EURUSD", "Other-Server", 5), ("BTCUSD", "MetaQuotes-Demo", 5)):
        with pytest.raises(ValueError, match="unsupported_fx_m1_profile"):
            fx_m1.Profile(*bad)
    with pytest.raises(ValueError, match="unsupported_fx_m1_profile"):
        fx_m1.Profile("EURUSD", "MetaQuotes-Demo", 3)
    # BI5 remains Dukascopy's format only.
    with pytest.raises(ValueError, match="unsupported_bi5_profile"):
        BI5Profile(Instrument.forex("EURUSD", "mt5"), TimeProfile.BI5_HOUR, 5)
    with pytest.raises(ValueError, match="unsupported_instrument"):
        Instrument("other", "otc", "forex", MarketType.FOREX, "EURUSD", "EUR", "USD", None)


@pytest.mark.parametrize("newline", ["\r\n", "\n"])
def test_decode_exact_prices_and_server_time(newline):
    bars = fx_m1.decode(csv(WEEK, 2, newline=newline), EURUSD)
    assert [b.time_us for b in bars] == [us(2025, 1, 5, 22), us(2025, 1, 5, 22, 1)]
    assert bars[0] == fx_m1.M1Bar(us(2025, 1, 5, 22), 103500, 103504, 103497, 103501, 3, 12)
    # Summer: server Monday 00:00 EEST = Sunday 21:00 UTC.
    assert fx_m1.decode(csv(datetime(2025, 4, 7), 1), EURUSD)[0].time_us == us(2025, 4, 6, 21)


@pytest.mark.parametrize(
    "data,reason",
    [
        (b"x" * (fx_m1.MAX_FILE + 1), "mt5_file_limit"),
        ("<DATE>\tö\n".encode(), "mt5_not_ascii"),
        (csv(WEEK, 2).rstrip(b"\n"), "mt5_line_endings"),
        (
            csv(WEEK, 2, newline="\n").replace(b"\n", b"\r\n", 1).replace(b"\r\n", b"\n", 1)
            + b"\r",
            "mt5_line_endings",
        ),
        (csv(WEEK, 2).replace(b"<SPREAD>", b"<SPREADX>"), "mt5_header_mismatch"),
        ((fx_m1.HEADER + "\r\n").encode(), "mt5_row_limit"),
        (csv(WEEK, 2).replace(b"1.03500\t", b"1.0350\t", 1), "mt5_row_invalid:2"),
        (csv(WEEK, 2).replace(b"\t0\t12", b"\t5\t12", 1), "mt5_row_invalid:2"),
        (csv(WEEK, 2).replace(b":00:00", b":00:30", 1), "mt5_row_invalid:2"),
        (csv(WEEK, 2).replace(b"1.03504", b"1.03490", 1), "mt5_bar_invalid:2"),
        (csv(WEEK, 2).replace(b"\t3\t0\t12", b"\t0\t0\t12", 1), "mt5_bar_invalid:2"),
    ],
    ids=lambda v: v if isinstance(v, str) else "bytes",
)
def test_decode_fails_closed(data, reason):
    with pytest.raises(ValueError, match=reason):
        fx_m1.decode(data, EURUSD)


def test_decode_rejects_order_duplicates_and_impossible_server_times():
    lines = [fx_m1.HEADER, row(WEEK + timedelta(minutes=1)), row(WEEK)]
    with pytest.raises(ValueError, match="mt5_time_order:3"):
        fx_m1.decode(("\r\n".join(lines) + "\r\n").encode(), EURUSD)
    lines = [fx_m1.HEADER, row(WEEK), row(WEEK)]
    with pytest.raises(ValueError, match="mt5_time_order:3"):
        fx_m1.decode(("\r\n".join(lines) + "\r\n").encode(), EURUSD)
    # Europe/Athens: 30.03.2025 03:30 does not exist, 26.10.2025 03:30 happens twice.
    for wall, reason in (
        (datetime(2025, 3, 30, 3, 30), "nonexistent"),
        (datetime(2025, 10, 26, 3, 30), "ambiguous"),
    ):
        data = (fx_m1.HEADER + "\r\n" + row(wall) + "\r\n").encode()
        with pytest.raises(ValueError, match=f"mt5_time_invalid:2:{reason}"):
            fx_m1.decode(data, EURUSD)


def test_broker_session_follows_new_york_and_server_midnight():
    winter = fx_m1.sessions(EURUSD, TimeRange(us(2025, 1, 6), us(2025, 1, 8)))
    assert winter == (TimeRange(us(2025, 1, 6), us(2025, 1, 8)),)
    full = fx_m1.sessions(EURUSD, TimeRange(us(2025, 1, 4), us(2025, 1, 12)))
    assert full == (TimeRange(us(2025, 1, 5, 22), us(2025, 1, 10, 22)),)
    # US already on summer time, EU not yet: the market opens 21:00 UTC, but the server's
    # week starts at its own midnight, 22:00 UTC. Friday close follows New York (21:00 UTC).
    mismatch = fx_m1.sessions(EURUSD, TimeRange(us(2025, 3, 8), us(2025, 3, 16)))
    assert mismatch == (TimeRange(us(2025, 3, 9, 22), us(2025, 3, 14, 21)),)
    summer = fx_m1.sessions(EURUSD, TimeRange(us(2025, 4, 5), us(2025, 4, 13)))
    assert summer == (TimeRange(us(2025, 4, 6, 21), us(2025, 4, 11, 21)),)


def test_bar_grid_utc_and_fx_day():
    assert len(fx_m1.buckets(TimeRange(us(2025, 1, 6), us(2025, 1, 7)), 3600)) == 24
    with pytest.raises(ValueError, match="fx_bar_bounds"):
        fx_m1.buckets(TimeRange(us(2025, 1, 6, 0, 1), us(2025, 1, 7)), 3600)
    with pytest.raises(ValueError, match="fx_timeframe"):
        fx_m1.buckets(TimeRange(us(2025, 1, 6), us(2025, 1, 7)), 120)
    # FX day: 17:00 New York, 22:00 UTC in winter, 21:00 UTC in summer.
    day = fx_m1.buckets(TimeRange(us(2025, 1, 5, 22), us(2025, 1, 6, 22)), 86400)
    assert day == (TimeRange(us(2025, 1, 5, 22), us(2025, 1, 6, 22)),)
    four = fx_m1.buckets(TimeRange(us(2025, 4, 6, 21), us(2025, 4, 7, 21)), 14400)
    assert [b.start_us for b in four] == [
        us(2025, 4, 6, 21) + k * 4 * 3600 * 10**6 for k in range(6)
    ]
    with pytest.raises(ValueError, match="fx_bar_bounds"):
        fx_m1.buckets(TimeRange(us(2025, 1, 6), us(2025, 1, 7)), 86400)


def test_ingest_unchanged_overlap_conflict_and_immutability(tmp_path):
    root = tmp_path / "store"
    first = fx_m1.ingest(root, write(tmp_path, "a.csv", csv(WEEK, 120)), EURUSD)
    assert first["status"] == "imported" and first["revision_rows"] == 120
    assert (
        fx_m1.ingest(root, write(tmp_path, "a.csv", csv(WEEK, 120)), EURUSD)["status"]
        == "unchanged"
    )
    # A later export overlapping identically adds only new minutes.
    later = csv(WEEK + timedelta(minutes=60), 120, offset=60)
    second = fx_m1.ingest(root, write(tmp_path, "b.csv", later), EURUSD)
    assert (second["added_rows"], second["overlap_rows"], second["revision_rows"]) == (60, 60, 180)
    # Changed values for a stored minute are a conflict; nothing is written.
    changed = csv(WEEK + timedelta(minutes=10), 5, offset=99)
    with pytest.raises(ValueError, match="fx_m1_conflict"):
        fx_m1.ingest(root, write(tmp_path, "c.csv", changed), EURUSD)
    with fx_m1.reader(root) as rd:
        (entry,) = rd.series()
        assert entry["revision_id"] == second["revision_id"]
        old = rd.revision(EURUSD.series_id, first["revision_id"])
        assert sum(1 for _ in rd.minutes(old, TimeRange(us(2025, 1, 5), us(2025, 1, 7)))) == 120
    db = sqlite3.connect(root / fx_m1.DATABASE)
    for statement in ("UPDATE bars SET close=1", "DELETE FROM bars", "DELETE FROM revisions"):
        with pytest.raises(sqlite3.DatabaseError, match="fx_m1_immutable"):
            db.execute(statement)
    db.close()
    assert fx_m1.verify(root) == {"pass": True, "revisions": 2, "failures": []}


def test_verify_detects_tampering(tmp_path):
    root = tmp_path / "store"
    fx_m1.ingest(root, write(tmp_path, "a.csv", csv(WEEK, 30)), EURUSD)
    db = sqlite3.connect(root / fx_m1.DATABASE)
    db.execute("DROP TRIGGER bars_immutable_UPDATE")
    db.execute("UPDATE bars SET close=close+1")
    db.commit()
    db.close()
    report = fx_m1.verify(root)
    assert report["pass"] is False and report["failures"][0].endswith(":manifest")


def test_store_refuses_hardlinked_database_and_relative_root(tmp_path):
    root = tmp_path / "store"
    fx_m1.ingest(root, write(tmp_path, "a.csv", csv(WEEK, 5)), EURUSD)
    (tmp_path / "link").hardlink_to(root / fx_m1.DATABASE)
    with pytest.raises(ValueError, match="fx_m1_store_link"):
        fx_m1.verify(root)
    with pytest.raises(ValueError, match="absolute_root_required"):
        fx_m1.verify(Path("relative"))


def completed(tmp_path, data: bytes, interval: TimeRange, timeframe: int) -> list[fx_m1.FxBar]:
    root = tmp_path / "store"
    result = fx_m1.ingest(root, write(tmp_path, "w.csv", data), EURUSD)
    with fx_m1.reader(root) as rd:
        revision = rd.revision(EURUSD.series_id, result["revision_id"])
        return rd.completed(revision, interval, timeframe)


def test_quiet_minutes_keep_bars_complete_and_long_holes_are_gaps(tmp_path):
    # Minute 0 (rollover) and the week's last minute have no ticks: normal, not lost data.
    skip = {0, 30, *range(200, 216), *range(300, 315)}
    bars = completed(
        tmp_path,
        csv(WEEK, WEEK_MINUTES, skip),
        TimeRange(us(2025, 1, 5, 22), us(2025, 1, 6, 2)),
        3600,
    )
    assert [b.bar.coverage for b in bars] == [
        Coverage.COMPLETE,
        Coverage.COMPLETE,
        Coverage.COMPLETE,
        Coverage.UNKNOWN,
    ]
    assert bars[3].bar.reasons == "gap" and bars[3].bar.close is None  # 16-minute hole
    assert bars[0].present_minutes == 58 and bars[0].session_minutes == 60
    assert bars[0].bar.open == Decimal("1.03501")  # first traded minute, not the quiet one
    assert bars[0].tick_count == 58 * 3 and bars[0].min_spread_points == 12
    assert bars[0].bar.volume_base is None and bars[0].bar.delta_base is None
    # 15 missing minutes (300..314) stay quiet: hour 5 (minutes 300..359) is complete.
    later = completed(
        tmp_path / "x",
        csv(WEEK, WEEK_MINUTES, skip),
        TimeRange(us(2025, 1, 6, 3), us(2025, 1, 6, 4)),
        3600,
    )
    assert later[0].bar.coverage == Coverage.COMPLETE


def test_one_minute_bars_flat_fill_quiet_minutes_and_skip_before_first_tick(tmp_path):
    bars = completed(
        tmp_path, csv(WEEK, 10, {0, 4}), TimeRange(us(2025, 1, 5, 22), us(2025, 1, 5, 22, 6)), 60
    )
    kinds = [(b.bar.coverage, b.bar.reasons) for b in bars]
    assert kinds[0] == (Coverage.EXCLUDED, "no_ticks")  # before the session's first tick
    assert kinds[4] == (Coverage.RECOVERED, "no_ticks_flat")
    assert bars[4].bar.open == bars[4].bar.close == bars[3].bar.close and bars[4].tick_count == 0
    assert all(k == (Coverage.COMPLETE, "") for k in kinds[1:4] + kinds[5:])


def test_closed_weekend_and_not_loaded(tmp_path):
    data = csv(WEEK, WEEK_MINUTES)
    days = completed(tmp_path, data, TimeRange(us(2025, 1, 5, 22), us(2025, 1, 12, 22)), 86400)
    assert [b.bar.coverage for b in days] == [Coverage.COMPLETE] * 5 + [Coverage.EXCLUDED] * 2
    assert {b.bar.reasons for b in days[5:]} == {"declared_closed"}
    tail = completed(
        tmp_path / "y", csv(WEEK, 60), TimeRange(us(2025, 1, 5, 22), us(2025, 1, 6, 0)), 3600
    )
    assert (tail[1].bar.coverage, tail[1].bar.reasons) == (Coverage.UNKNOWN, "not_loaded")


def test_quality_spans(tmp_path):
    root = tmp_path / "store"
    result = fx_m1.ingest(
        root, write(tmp_path, "w.csv", csv(WEEK, 120, {5, *range(50, 70)})), EURUSD
    )
    with fx_m1.reader(root) as rd:
        revision = rd.revision(EURUSD.series_id, result["revision_id"])
        spans = rd.quality(revision, TimeRange(us(2025, 1, 5, 21), us(2025, 1, 6, 1)))
    assert [(s.start_us, s.end_us, kind) for s, kind in spans] == [
        (us(2025, 1, 5, 21), us(2025, 1, 5, 22), "declared_closed"),
        (us(2025, 1, 5, 22), us(2025, 1, 5, 22, 5), "complete"),
        (us(2025, 1, 5, 22, 5), us(2025, 1, 5, 22, 6), "quiet"),
        (us(2025, 1, 5, 22, 6), us(2025, 1, 5, 22, 50), "complete"),
        (us(2025, 1, 5, 22, 50), us(2025, 1, 5, 23, 10), "gap"),
        (us(2025, 1, 5, 23, 10), us(2025, 1, 6, 0), "complete"),
        (us(2025, 1, 6, 0), us(2025, 1, 6, 1), "not_loaded"),
    ]


def test_cli_receipts(tmp_path, capsys):
    root = tmp_path / "store"
    source = write(tmp_path, "a.csv", csv(WEEK, 30))
    fx_m1.main(
        [
            "ingest",
            "--root",
            str(root),
            "--file",
            str(source),
            "--symbol",
            "EURUSD",
            "--server",
            "MetaQuotes-Demo",
        ]
    )
    assert json.loads(capsys.readouterr().out)["status"] == "imported"
    fx_m1.main(["verify", "--root", str(root)])
    assert json.loads(capsys.readouterr().out)["pass"] is True
    bad = write(tmp_path, "bad.csv", b"nope\r\n")
    with pytest.raises(SystemExit) as stop:
        fx_m1.main(
            [
                "ingest",
                "--root",
                str(root),
                "--file",
                str(bad),
                "--symbol",
                "EURUSD",
                "--server",
                "MetaQuotes-Demo",
            ]
        )
    assert stop.value.code == 1
    assert json.loads(capsys.readouterr().out) == {
        "status": "failed",
        "reason": "mt5_header_mismatch",
    }
