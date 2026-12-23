"""MT5 M1 Bid bars: decoder, time profile, broker session, append-only store, completed bars.

Synthetic data only: the repository is public and real exports never enter Git.
"""

from contextlib import closing
from datetime import datetime, timedelta, timezone
from decimal import Decimal
import hashlib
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


def csv(
    start: datetime,
    minutes: int,
    skip=(),
    *,
    newline: str = "\r\n",
    offset: int = 0,
    ticks=3,
) -> bytes:
    lines = [fx_m1.HEADER]
    for i in range(minutes):
        if i not in skip:
            count = ticks(i) if callable(ticks) else ticks
            lines.append(row(start + timedelta(minutes=i), i + offset, ticks=count))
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
        *(
            (csv(WEEK, 2).replace(b"\t0\t12", b"\t" + vol + b"\t12", 1), "mt5_row_invalid:2")
            for vol in (b"1" * 19, b"0" * 19, b"-5", b"+5", b"5.0", b"1e3", b"", b" ", b"abc")
        ),
        (csv(WEEK, 2).replace(b":00:00", b":00:30", 1), "mt5_row_invalid:2"),
        (csv(WEEK, 2).replace(b"1.03504", b"1.03490", 1), "mt5_bar_invalid:2"),
        (csv(WEEK, 2).replace(b"\t3\t0\t12", b"\t0\t0\t12", 1), "mt5_bar_invalid:2"),
    ],
    ids=lambda v: v if isinstance(v, str) else "bytes",
)
def test_decode_fails_closed(data, reason):
    with pytest.raises(ValueError, match=reason):
        fx_m1.decode(data, EURUSD)


@pytest.mark.parametrize("vol", [0, 5, 1_234_567_890, 10**18 - 1])
def test_decode_accepts_and_drops_volume(vol):
    data = (fx_m1.HEADER + "\r\n" + row(WEEK, vol=vol) + "\r\n").encode()
    assert fx_m1.decode(data, EURUSD) == fx_m1.decode(csv(WEEK, 1), EURUSD)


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
    assert fx_m1.verify(root) == {
        "pass": True,
        "revisions": 2,
        "failures": [],
        "quality_rules": [fx_m1.GAP_RULE, fx_m1.MARKET_CALENDAR],
    }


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


def completed(
    tmp_path, data: bytes, interval: TimeRange, timeframe: int, profile=EURUSD
) -> list[fx_m1.FxBar]:
    root = tmp_path / "store"
    result = fx_m1.ingest(root, write(tmp_path, "w.csv", data), profile)
    with fx_m1.reader(root) as rd:
        revision = rd.revision(profile.series_id, result["revision_id"])
        return rd.completed(revision, interval, timeframe)


def kinds(bars: list[fx_m1.FxBar]) -> list[str]:
    return [b.bar.reasons or "complete" for b in bars]


# Minutes after the session opens (Sunday 22:00 UTC = 17:00 New York, week of WEEK).
def at(minute: int) -> int:
    return us(2025, 1, 5, 22) + minute * MIN


def test_rollover_minutes_are_quiet_and_bar_fields(tmp_path):
    # 17:00-17:25 New York has no ticks: rollover, normal on any provider.
    bars = completed(tmp_path, csv(WEEK, 120, range(25)), TimeRange(at(0), at(120)), 3600)
    assert kinds(bars) == ["complete", "complete"]
    assert (bars[0].present_minutes, bars[0].session_minutes, bars[0].missing_minutes) == (
        35,
        60,
        0,
    )
    assert bars[0].bar.open == Decimal("1.03503")  # first traded minute (i=25), not a quiet one
    assert bars[0].tick_count == 35 * 3 and bars[0].min_spread_points == 12
    assert bars[0].bar.volume_base is None and bars[0].bar.delta_base is None


def test_rollover_window_edge(tmp_path):
    # Busy market (50 ticks/min). A run ending at 17:30 New York is inside the window;
    # one minute later it is outside and, at that rate, lost data.
    inside = completed(
        tmp_path, csv(WEEK, 60, range(25, 30), ticks=50), TimeRange(at(0), at(60)), 3600
    )
    outside = completed(
        tmp_path / "x", csv(WEEK, 60, range(26, 31), ticks=50), TimeRange(at(0), at(60)), 3600
    )
    assert (kinds(inside), kinds(outside)) == (["complete"], ["gap"])


@pytest.mark.parametrize(
    "ticks,run,expected",
    [
        (1, 13, "complete"),  # 1 tick/min: 13 empty minutes are plausible (13 <= 13.8155)
        (1, 14, "gap"),
        (3, 4, "complete"),  # 12 <= 13.8155
        (3, 5, "gap"),
        (50, 1, "gap"),  # a busy market does not go silent for a minute: lost data
        (lambda i: 13 + i % 2, 1, "complete"),  # 13.5 ticks/min: 13.5 <= 13.8155
        (lambda i: 1 if i < 300 else 50, 5, "gap"),  # quiet before, busy after: the higher rate
    ],
)
def test_missing_runs_outside_rollover_follow_the_local_tick_rate(tmp_path, ticks, run, expected):
    skip = range(300, 300 + run)  # 03:00 UTC, Asian session
    bars = completed(tmp_path, csv(WEEK, 600, skip, ticks=ticks), TimeRange(at(300), at(360)), 3600)
    assert kinds(bars) == [expected]


def test_quality_does_not_depend_on_where_the_request_starts(tmp_path):
    # A 5-minute run at 3 ticks/min is a gap; asking only for its tail must not shrink it.
    data = csv(WEEK, 600, range(300, 305))
    bars = completed(tmp_path, data, TimeRange(at(302), at(306)), 60)
    assert kinds(bars) == ["gap", "gap", "gap", "complete"]
    hour = completed(tmp_path / "x", data, TimeRange(at(300), at(360)), 3600)
    assert (hour[0].missing_minutes, hour[0].present_minutes, hour[0].bar.close) == (5, 55, None)


def test_server_without_tick_counts_and_market_week_open(tmp_path, monkeypatch):
    monkeypatch.setitem(
        fx_m1.SERVERS, "Test-Server", fx_m1.Server("Europe/Athens", "market", False, "test")
    )
    profile = fx_m1.Profile("EURUSD", "Test-Server", 5)
    assert profile.series_id != EURUSD.series_id
    # Without tick counts, a missing minute outside rollover cannot be shown to be quiet.
    bars = completed(
        tmp_path, csv(WEEK, 600, {300}, ticks=1), TimeRange(at(300), at(360)), 3600, profile
    )
    assert kinds(bars) == ["gap"]
    # Week open "market": 17:00 New York even while the server clock is an hour behind.
    week = fx_m1.sessions(profile, TimeRange(us(2025, 3, 8), us(2025, 3, 16)))
    assert week == (TimeRange(us(2025, 3, 9, 21), us(2025, 3, 14, 21)),)
    with pytest.raises(ValueError, match="unsupported_fx_server"):
        fx_m1.Server("Europe/Athens", "other", True, "test")


def test_market_closures_christmas_and_new_year(tmp_path):
    week = fx_m1.sessions(EURUSD, TimeRange(us(2025, 12, 20), us(2026, 1, 3)))
    assert week == (
        TimeRange(us(2025, 12, 21, 22), us(2025, 12, 24, 22)),
        TimeRange(us(2025, 12, 25, 22), us(2025, 12, 26, 22)),
        TimeRange(us(2025, 12, 28, 22), us(2025, 12, 31, 22)),
        TimeRange(us(2026, 1, 1, 22), us(2026, 1, 2, 22)),
    )
    # Server Thursday 25.12 has no bars: the FX day is closed, not a gap.
    data = csv(datetime(2025, 12, 22), 5 * 1440 - 1, range(3 * 1440, 4 * 1440))
    days = completed(tmp_path, data, TimeRange(us(2025, 12, 21, 22), us(2025, 12, 26, 22)), 86400)
    assert kinds(days) == ["complete", "complete", "complete", "declared_closed", "complete"]


def test_one_minute_bars_flat_fill_quiet_minutes_and_skip_before_first_tick(tmp_path):
    bars = completed(
        tmp_path, csv(WEEK, 10, {0, 4}), TimeRange(us(2025, 1, 5, 22), us(2025, 1, 5, 22, 6)), 60
    )
    kinds = [(b.bar.coverage, b.bar.reasons) for b in bars]
    assert kinds[0] == (Coverage.EXCLUDED, "no_ticks")  # before the session's first tick
    assert kinds[4] == (Coverage.RECOVERED, "no_ticks_flat")
    assert bars[4].bar.open == bars[4].bar.close == bars[3].bar.close and bars[4].tick_count == 0
    assert all(k == (Coverage.COMPLETE, "") for k in kinds[1:4] + kinds[5:])
    # The flat price comes from the session, even when the request starts after it.
    alone = completed(tmp_path / "x", csv(WEEK, 10, {0, 4}), TimeRange(at(4), at(5)), 60)
    assert alone[0].bar.coverage == Coverage.RECOVERED and alone[0].bar.close == bars[3].bar.close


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


# R2 review (PR #54) regressions.


@pytest.mark.parametrize("after,expected", [(1, "no_ticks_flat"), (50, "gap")])
def test_coverage_that_depends_on_later_ticks_says_when_it_is_known(tmp_path, after, expected):
    # Same prefix, different future: the classification may change, but the bar says it
    # was not final until the tick rate after the run was seen.
    data = csv(WEEK, 600, {300}, ticks=lambda i: 1 if i < 301 else after)
    bars = completed(tmp_path, data, TimeRange(at(299), at(302)), 60)
    assert kinds(bars) == ["complete", expected, "complete"]
    assert bars[1].available_at_us == at(301) + fx_m1.NEIGHBOUR_MINUTES * MIN
    assert bars[0].available_at_us == bars[0].bar.end_us
    assert bars[2].available_at_us == bars[2].bar.end_us
    # Inside rollover the minute confirming the run's end must close.
    early = completed(tmp_path / "x", csv(WEEK, 60, {3}), TimeRange(at(3), at(4)), 60)
    assert early[0].available_at_us == at(5)


def test_rollover_right_edge_waits_for_a_completed_confirmation_minute(tmp_path):
    bounds = TimeRange(at(29), at(30))
    (ended,) = completed(tmp_path / "ended", csv(WEEK, 80, {29}, ticks=50), bounds, 60)
    (extended,) = completed(tmp_path / "extended", csv(WEEK, 80, {29, 30}, ticks=50), bounds, 60)
    # Both revisions have the same completed minutes through 17:30 New York.
    assert ended.available_at_us > at(30) and extended.available_at_us > at(30)
    assert (ended.bar.reasons, ended.available_at_us) == ("no_ticks_flat", at(31))
    assert (extended.bar.reasons, extended.available_at_us) == ("gap", at(41))


@pytest.mark.parametrize("length,reason", [(40, "no_ticks_flat"), (120, "gap")])
def test_full_rollover_and_long_gap_share_the_latest_proof_time(tmp_path, length, reason):
    first = 1440 - 10  # Monday 16:50 New York; the market is already open.
    (bar,) = completed(
        tmp_path,
        csv(WEEK, 1600, range(first, first + length), ticks=50),
        TimeRange(at(first), at(first + 1)),
        60,
    )
    assert (bar.bar.reasons, bar.available_at_us) == (reason, at(first + 41))


@pytest.mark.parametrize("ticks", [1, 50])
def test_long_run_outside_rollover_is_a_gap_before_its_end(tmp_path, ticks):
    (bar,) = completed(
        tmp_path,
        csv(WEEK, 600, range(300, 450), ticks=ticks),
        TimeRange(at(300), at(301)),
        60,
    )
    assert (bar.bar.reasons, bar.available_at_us) == ("gap", at(314))


def test_rollover_run_confirmed_at_loaded_session_edge(tmp_path):
    close = us(2025, 1, 10, 22)
    (bar,) = completed(
        tmp_path,
        csv(datetime(2025, 1, 10, 23, 56), 3),
        TimeRange(close - MIN, close),
        60,
    )
    assert (bar.bar.reasons, bar.available_at_us) == ("no_ticks_flat", close)


def test_manifest_pins_source_spans(tmp_path):
    root = tmp_path / "store"
    fx_m1.ingest(root, write(tmp_path, "a.csv", csv(WEEK, 30)), EURUSD)
    db = sqlite3.connect(root / fx_m1.DATABASE)
    db.execute("DROP TRIGGER sources_immutable_UPDATE")
    db.execute("UPDATE sources SET first_us=first_us+60000000")
    db.commit()
    db.close()
    report = fx_m1.verify(root)
    assert report["pass"] is False and report["failures"][0].endswith(":manifest")


def test_quotes_in_closed_market_time_are_refused(tmp_path):
    christmas = datetime(2025, 12, 25, 12)  # server time, inside the closed FX day
    data = (fx_m1.HEADER + "\r\n" + row(christmas) + "\r\n").encode()
    with pytest.raises(ValueError, match="fx_m1_quotes_in_closed_session"):
        fx_m1.ingest(tmp_path / "store", write(tmp_path, "x.csv", data), EURUSD)
    assert not (tmp_path / "store" / fx_m1.DATABASE).exists()
    # A store written under another calendar: verify and any read of that time say so.
    root = tmp_path / "store2"
    result = fx_m1.ingest(root, write(tmp_path, "a.csv", csv(datetime(2025, 12, 22), 30)), EURUSD)
    db = sqlite3.connect(root / fx_m1.DATABASE)
    db.execute(
        "INSERT INTO bars SELECT series_id, ?, open, high, low, close, tick_count, spread, "
        "source_order FROM bars LIMIT 1",
        [us(2025, 12, 25, 10)],
    )
    db.commit()
    db.close()
    assert any("quotes_in_closed_session:1" in f for f in fx_m1.verify(root)["failures"])
    with fx_m1.reader(root) as rd:
        revision = rd.revision(EURUSD.series_id, result["revision_id"])
        with pytest.raises(ValueError, match="fx_m1_quotes_in_closed_session"):
            rd.completed(revision, TimeRange(us(2025, 12, 25, 10), us(2025, 12, 25, 10, 1)), 60)


# FX-M1-03: stray quotes in a holiday closure are skipped. Server days 25.12.2025 (Thursday)
# and 1.1.2026 are closed; the server day is the FX day in winter.
CHRISTMAS = datetime(2025, 12, 25)
NEW_YEAR = datetime(2026, 1, 1)
CLOSED = "fx_m1_quotes_in_closed_session"


def span(start: datetime, minutes: int) -> list[datetime]:
    return [start + timedelta(minutes=i) for i in range(minutes)]


def quotes(*walls: datetime) -> bytes:
    rows = [row(wall, i) for i, wall in enumerate(walls)]
    return ("\r\n".join([fx_m1.HEADER, *rows]) + "\r\n").encode()


def stored(root: Path) -> list[int]:
    with closing(sqlite3.connect(root / fx_m1.DATABASE)) as db:
        return [t for (t,) in db.execute("SELECT time_us FROM bars ORDER BY time_us")]


def refused_without_store(tmp_path: Path, data: bytes, first_us: int, profile=EURUSD) -> None:
    root = tmp_path / "refused"
    with pytest.raises(ValueError) as error:
        fx_m1.ingest(root, write(tmp_path, "refused.csv", data), profile)
    assert str(error.value) == f"{CLOSED}:{first_us}"
    assert not root.exists()


def test_stray_holiday_quotes_are_skipped_and_the_rest_is_kept(tmp_path):
    root = tmp_path / "store"
    before = span(datetime(2025, 12, 24, 22), 119)
    after = span(datetime(2025, 12, 26), 60)
    holiday = [CHRISTMAS + timedelta(minutes=17 * i) for i in range(77)]
    data = quotes(*before, *holiday, *after)
    source = write(tmp_path, "a.csv", data)
    result = fx_m1.ingest(root, source, EURUSD)
    assert (result["status"], result["source_rows"], result["closed_rows"]) == ("imported", 256, 77)
    assert (result["added_rows"], result["overlap_rows"], result["revision_rows"]) == (179, 0, 179)
    # Prices of the kept rows are those of the file, not shifted by the skipped ones.
    kept = [bar for bar in fx_m1.decode(data, EURUSD) if not in_christmas(bar.time_us)]
    with fx_m1.reader(root) as rd:
        revision = rd.revision(EURUSD.series_id, result["revision_id"])
        assert list(rd.minutes(revision, TimeRange(us(2025, 12, 24), us(2025, 12, 27)))) == kept
        # The closure reads as closed, not as a gap.
        closed = TimeRange(us(2025, 12, 24, 22), us(2025, 12, 25, 22))
        assert rd.quality(revision, closed) == [(closed, "declared_closed")]
    with closing(sqlite3.connect(root / fx_m1.DATABASE)) as db:
        assert db.execute("SELECT sha256, size, rows FROM sources").fetchall() == [
            (hashlib.sha256(data).hexdigest(), len(data), 256)
        ]
    assert fx_m1.verify(root)["pass"] is True
    again = fx_m1.ingest(root, source, EURUSD)
    assert (again["status"], again["closed_rows"]) == ("unchanged", 77)
    # A later file over the same days: skipped rows are neither added nor an overlap.
    more = quotes(*before, *holiday, *after, datetime(2025, 12, 26, 1))
    second = fx_m1.ingest(root, write(tmp_path, "b.csv", more), EURUSD)
    assert (second["added_rows"], second["overlap_rows"], second["closed_rows"]) == (1, 179, 77)
    assert fx_m1.verify(root)["pass"] is True


def in_christmas(time_us: int) -> bool:
    return us(2025, 12, 24, 22) <= time_us < us(2025, 12, 25, 22)


def test_holiday_closure_edges(tmp_path):
    root = tmp_path / "store"
    edges = (
        datetime(2025, 12, 24, 23, 59),  # last minute before the closure
        CHRISTMAS,  # first inside
        datetime(2025, 12, 25, 23, 59),  # last inside
        datetime(2025, 12, 26),  # first after
    )
    result = fx_m1.ingest(root, write(tmp_path, "a.csv", quotes(*edges)), EURUSD)
    assert (result["closed_rows"], result["added_rows"]) == (2, 2)
    assert stored(root) == [us(2025, 12, 24, 21, 59), us(2025, 12, 25, 22)]


def test_holiday_row_limit_is_per_closure(tmp_path):
    root = tmp_path / "store"
    open_minute = datetime(2025, 12, 24, 12)
    data = quotes(open_minute, *span(CHRISTMAS, 120), *span(NEW_YEAR, 120))
    result = fx_m1.ingest(root, write(tmp_path, "a.csv", data), EURUSD)
    assert (result["closed_rows"], result["added_rows"]) == (240, 1)
    assert fx_m1.verify(root)["pass"] is True
    refused_without_store(
        tmp_path, quotes(open_minute, *span(CHRISTMAS, 121)), us(2025, 12, 24, 22)
    )
    refused_without_store(
        tmp_path,
        quotes(open_minute, CHRISTMAS, *span(NEW_YEAR, 121)),
        us(2025, 12, 31, 22),
    )


@pytest.mark.parametrize(
    "walls,first",
    [
        # Friday 1.1.2027 is closed; the weekend starts at its end.
        ((datetime(2026, 12, 31, 12), datetime(2027, 1, 1, 23, 59), datetime(2027, 1, 2)), 2),
        # Monday 25.12.2023 is closed; Sunday's last minute is still the weekend.
        ((datetime(2023, 12, 24, 23, 59), datetime(2023, 12, 25), datetime(2023, 12, 26)), 0),
        # Sunday 25.12.2022 is both a holiday and a weekend: the weekend wins.
        ((datetime(2022, 12, 23, 12), datetime(2022, 12, 25, 12), datetime(2022, 12, 26)), 1),
    ],
)
def test_weekend_quotes_next_to_a_holiday_refuse_the_file(tmp_path, walls, first):
    refused_without_store(
        tmp_path, quotes(*walls), fx_m1.decode(quotes(walls[first]), EURUSD)[0].time_us
    )
    rest = [wall for i, wall in enumerate(walls) if i != first]
    result = fx_m1.ingest(tmp_path / "store", write(tmp_path, "a.csv", quotes(*rest)), EURUSD)
    assert result["closed_rows"] == (0 if walls[first].year == 2022 else 1)


def test_holiday_minutes_before_the_server_week_opens_refuse_the_file(tmp_path, monkeypatch):
    # This server's Monday starts two hours after the market opens, inside the closed FX day.
    monkeypatch.setitem(
        fx_m1.SERVERS, "Test-Server", fx_m1.Server("Europe/London", "server_midnight", True, "test")
    )
    profile = fx_m1.Profile("EURUSD", "Test-Server", 5)
    tuesday = datetime(2023, 12, 26, 12)
    refused_without_store(
        tmp_path,
        quotes(datetime(2023, 12, 24, 23, 59), tuesday),
        us(2023, 12, 24, 23, 59),
        profile,
    )
    data = quotes(datetime(2023, 12, 25), tuesday)
    result = fx_m1.ingest(tmp_path / "store", write(tmp_path, "a.csv", data), profile)
    assert (result["closed_rows"], result["added_rows"]) == (1, 1)


def test_file_ending_inside_a_closure_covers_only_its_stored_rows(tmp_path):
    root = tmp_path / "store"
    data = quotes(*span(datetime(2025, 12, 24, 20), 60), *span(CHRISTMAS, 5))
    result = fx_m1.ingest(root, write(tmp_path, "a.csv", data), EURUSD)
    assert result["closed_rows"] == 5
    with fx_m1.reader(root) as rd:
        revision = rd.revision(EURUSD.series_id, result["revision_id"])
        assert rd.loaded(revision) == [TimeRange(us(2025, 12, 24, 18), us(2025, 12, 24, 19))]
        assert revision.last_us == us(2025, 12, 24, 18, 59)
    assert fx_m1.verify(root)["pass"] is True


@pytest.mark.parametrize(
    "data,manifest",
    [
        (
            csv(WEEK, 120, {5}),
            "1949fb24f3d1d73c3f6aaf82c4c42a5f4b88b4309e1e505554516abf74efc681",
        ),
        (
            csv(datetime(2025, 12, 22), 5 * 1440 - 1, range(3 * 1440, 4 * 1440)),
            "25d1c165f4ede864a7613db2d532966efecba727562bb3eb92a1f48a5efd9959",
        ),
    ],
    ids=["ordinary week", "Christmas week without holiday quotes"],
)
def test_files_without_holiday_quotes_keep_their_manifest(tmp_path, data, manifest):
    # Manifests recorded with the code before FX-M1-03.
    result = fx_m1.ingest(tmp_path / "store", write(tmp_path, "a.csv", data), EURUSD)
    assert result["manifest_sha256"] == manifest
    assert result["closed_rows"] == result["volume_rows"] == 0
    assert result["source_rows"] == result["added_rows"] == result["revision_rows"]


def with_volume(minutes: int, volume) -> bytes:
    lines = [row(WEEK + timedelta(minutes=i), i, vol=volume(i)) for i in range(minutes)]
    return ("\r\n".join([fx_m1.HEADER, *lines]) + "\r\n").encode()


def test_volume_is_counted_not_stored_and_never_a_conflict(tmp_path):
    root = tmp_path / "store"
    # Zero before minute 20, then nonzero in two of every three minutes: 40 - 13 rows.
    mixed = write(tmp_path, "a.csv", with_volume(60, lambda i: i * 1000 if i % 3 and i > 19 else 0))
    first = fx_m1.ingest(root, mixed, EURUSD)
    assert (first["added_rows"], first["volume_rows"]) == (60, 27)
    with fx_m1.reader(root) as rd:
        revision = rd.revision(EURUSD.series_id, first["revision_id"])
        stored_bars = tuple(rd.minutes(revision, TimeRange(at(0), at(60))))
        assert stored_bars == fx_m1.decode(csv(WEEK, 60), EURUSD)
        (hour,) = rd.completed(revision, TimeRange(at(0), at(60)), 3600)
    assert hour.bar.volume_base is None and hour.bar.delta_base is None
    again = fx_m1.ingest(root, mixed, EURUSD)
    assert (again["status"], again["volume_rows"]) == ("unchanged", 27)
    # Same prices, other volume: full overlap, whichever file has the volume.
    for name, data, count in (
        ("b.csv", with_volume(60, lambda i: 7), 60),
        ("c.csv", csv(WEEK, 60), 0),
    ):
        result = fx_m1.ingest(root, write(tmp_path, name, data), EURUSD)
        assert (result["added_rows"], result["overlap_rows"]) == (0, 60)
        assert (result["revision_rows"], result["volume_rows"]) == (60, count)
    assert fx_m1.verify(root)["pass"] is True


def test_volume_rows_include_skipped_holiday_rows(tmp_path):
    walls = [datetime(2025, 12, 24, 23, 59), CHRISTMAS, datetime(2025, 12, 26)]
    data = ("\r\n".join([fx_m1.HEADER, *(row(w, vol=9) for w in walls)]) + "\r\n").encode()
    result = fx_m1.ingest(tmp_path / "store", write(tmp_path, "a.csv", data), EURUSD)
    assert (result["source_rows"], result["closed_rows"], result["volume_rows"]) == (3, 1, 3)


def test_prices_are_exact_whatever_the_decimal_context(tmp_path):
    from decimal import localcontext

    with localcontext() as context:
        context.prec = 3
        bars = completed(tmp_path, csv(WEEK, 2), TimeRange(at(0), at(1)), 60)
    assert (bars[0].bar.open, bars[0].bar.high, bars[0].bar.low, bars[0].bar.close) == (
        Decimal("1.03500"),
        Decimal("1.03504"),
        Decimal("1.03497"),
        Decimal("1.03501"),
    )
    assert str(bars[0].bar.open) == "1.03500"


def test_quality_range_is_bounded(tmp_path):
    root = tmp_path / "store"
    result = fx_m1.ingest(root, write(tmp_path, "a.csv", csv(WEEK, 5)), EURUSD)
    with fx_m1.reader(root) as rd:
        revision = rd.revision(EURUSD.series_id, result["revision_id"])
        too_long = TimeRange(us(2025, 1, 1), us(2025, 1, 1) + fx_m1.MAX_RANGE_US + MIN)
        with pytest.raises(ValueError, match="fx_bar_bounds"):
            rd.quality(revision, too_long)
