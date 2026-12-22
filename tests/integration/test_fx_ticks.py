from datetime import datetime, timezone
from decimal import Decimal, localcontext
from io import BytesIO
import json
from pathlib import Path
import sqlite3
import subprocess
import sys

import pytest

from liqva import fx_m1, fx_ticks, fx_ticks_csv
from liqva.domain.v2 import TimeRange
from liqva.ownership import owner
from liqva.sdk_fx_bars import FXBarRequest

PROFILE = fx_m1.Profile.mt5("EURUSD", "MetaQuotes-Demo")
HEADER = fx_ticks_csv.HEADER
DAY = "2025.01.06"
CLI = Path(__file__).resolve().parents[2] / "scripts" / "fx_ticks.py"


def row(time, bid="1.20000", ask="1.20003", flags=6, *, day=DAY):
    return f"{day}\t{time}\t{bid}\t{ask}\t\t\t{flags}".encode()


def wire(*rows, newline=b"\n"):
    return newline.join((HEADER, *rows, b""))


def source(path, *rows, **kwargs):
    path.write_bytes(wire(*rows, **kwargs))
    return path


def utc(hour, minute, second=0, millis=0, *, month=1, day=6):
    stamp = datetime(2025, month, day, hour, minute, second, tzinfo=timezone.utc)
    return int(stamp.timestamp()) * 1_000_000 + millis * 1_000


def test_flags_duplicates_milliseconds_and_nonpositive_spread():
    data = wire(
        row("12:00:00.007"),
        row("12:00:00.007", "1.20005", "", 2),
        row("12:00:00.007", "", "1.20005", 4),
        row("12:00:00.007", "", "1.20005", 4),
        row("12:00:00.009", "", "1.20007", 4),
        newline=b"\r\n",
    )
    ticks = list(fx_ticks_csv.decode(BytesIO(data), PROFILE))
    stamp = utc(10, 0, millis=7)
    assert ticks == [
        (stamp, 0, 120000, 120003, 6),
        (stamp, 1, 120005, 120003, 2),
        (stamp, 2, 120005, 120005, 4),
        (stamp, 3, 120005, 120005, 4),
        (stamp + 2000, 0, 120005, 120007, 4),
    ]
    assert [tick.nonpositive_spread for tick in ticks] == [False, True, True, True, False]


@pytest.mark.parametrize(
    "data,reason",
    [
        (wire(), "empty"),
        (b"\xef\xbb\xbf" + wire(row("12:00:00.000")), "header"),
        (wire(row("12:00:00.000"))[:-1], "line_endings"),
        (wire(row("12:00:00.000")) + b"\n", "row"),
        (wire(row("12:00:00.000"), row("12:00:00.001") + b"\r"), "row"),
        (wire(row("12:00:00.00")), "row"),
        (wire(row("12:00:60.000")), "time"),
        (wire(row("12:00:00.000", day="2025.02.29")), "time"),
        (wire(row("12:00:00.000", "1.2000")), "row"),
        (wire(row("12:00:00.000", "0.00000")), "price"),
        (wire(row("12:00:00.000", "", "1.20003", 6)), "flags"),
        (wire(row("12:00:00.000", flags=2)), "flags"),
        (wire(row("12:00:00.000", flags=14)), "row"),
        (wire(row("12:00:00.000").replace(b"\t\t\t6", b"\t\t0\t6")), "row"),
        (wire(row("12:00:00.000", "", "1.20003", 4)), "missing_initial_side"),
        (wire(row("12:00:00.002"), row("12:00:00.001")), "time_order"),
        (wire(b"0" * 129), "limit"),
    ],
)
def test_rejects_invalid_export(data, reason):
    with pytest.raises(ValueError, match=rf"^mt5_ticks_{reason}(?::|$)"):
        list(fx_ticks_csv.decode(BytesIO(data), PROFILE))


@pytest.mark.parametrize("limit", ["MAX_ROWS", "MAX_FILE"])
def test_stream_limits(monkeypatch, limit):
    one = wire(row("12:00:00.001"))
    two = wire(row("12:00:00.001"), row("12:00:00.002"))
    monkeypatch.setattr(fx_ticks_csv, limit, 1 if limit == "MAX_ROWS" else len(one))
    assert len(list(fx_ticks_csv.decode(BytesIO(one), PROFILE))) == 1
    with pytest.raises(ValueError, match="mt5_ticks_limit"):
        list(fx_ticks_csv.decode(BytesIO(two), PROFILE))


def test_dst_bounds():
    data = wire(
        row("02:59:59.999", day="2025.03.30"),
        row("04:00:00.000", day="2025.03.30"),
        row("02:59:59.999", day="2025.10.26"),
        row("04:00:00.000", day="2025.10.26"),
    )
    stamps = [tick.time_us for tick in fx_ticks_csv.decode(BytesIO(data), PROFILE)]
    assert stamps == [
        utc(0, 59, 59, 999, month=3, day=30),
        utc(1, 0, month=3, day=30),
        utc(23, 59, 59, 999, month=10, day=25),
        utc(2, 0, month=10, day=26),
    ]
    for day, reason in (
        ("2025.03.30", "nonexistent_local_time"),
        ("2025.10.26", "ambiguous_local_time"),
    ):
        with pytest.raises(ValueError, match=reason):
            list(fx_ticks_csv.decode(BytesIO(wire(row("03:30:00.002", day=day))), PROFILE))


def test_jpy_exact_scale():
    jpy = fx_m1.Profile.mt5("USDJPY", "MetaQuotes-Demo")
    data = wire(row("12:00:00.003", "130.125", "130.128"))
    assert list(fx_ticks_csv.decode(BytesIO(data), jpy))[0][2:] == (130125, 130128, 6)
    with pytest.raises(ValueError, match="mt5_ticks_row"):
        list(fx_ticks_csv.decode(BytesIO(data), PROFILE))


def test_overlap_append_old_revision_and_idempotent_retry(tmp_path):
    root = tmp_path / "store"
    a, b, c = (row(f"12:0{n}:00.000") for n in range(3))
    export = tmp_path / "export.csv"
    first = fx_ticks.ingest(root, source(export, a, b, b), PROFILE)
    second = fx_ticks.ingest(root, source(export, b, b, c), PROFILE)
    assert (second["rows"], second["added_rows"], second["parent"]) == (3, 1, first["revision_id"])
    retry = fx_ticks.ingest(root, source(export, a, b, b), PROFILE)
    assert retry["status"] == "unchanged" and retry["revision_id"] == first["revision_id"]
    earlier = fx_ticks.ingest(root, source(export, row("11:59:00.000"), a), PROFILE)
    assert earlier["added_rows"] == 1 and earlier["parent"] == second["revision_id"]
    request = FXBarRequest(TimeRange(utc(9, 59), utc(10, 3)), 60, "bid", utc(10, 3))
    for receipt, counts in ((earlier, [1, 1, 2, 1]), (second, [1, 2, 1]), (first, [1, 2])):
        with fx_ticks.reader(root, receipt["revision_id"]) as reader:
            assert [bar.quote_count for bar in reader.completed_bars(request)] == counts
    assert fx_ticks.verify(root) == {"pass": True, "revisions": 3, "series": 1}


def test_conflicts_reject_changes_deletions_additions_and_late_parse_failure(tmp_path, monkeypatch):
    root = tmp_path / "store"
    export = tmp_path / "export.csv"
    first, middle, last = (row(f"12:00:00.00{n}") for n in (1, 3, 5))
    original = fx_ticks.ingest(root, source(export, first, middle, middle, last), PROFILE)
    conflicts = [
        (first, row("12:00:00.003", "1.21000"), middle, last),
        (first, middle, last),
        (first, row("12:00:00.002"), middle, middle, last),
        (first, middle, middle, middle, last),
    ]
    for attempt in conflicts:
        with pytest.raises(ValueError, match="fx_ticks_overlap_conflict"):
            fx_ticks.ingest(root, source(export, *attempt), PROFILE)
    monkeypatch.setattr(fx_ticks, "BATCH", 1)
    with pytest.raises(ValueError, match="mt5_ticks_row:3"):
        fx_ticks.ingest(root, source(export, row("12:01:00.000"), b"invalid"), PROFILE)
    assert fx_ticks.verify(root)["revisions"] == 1
    with fx_ticks.reader(root, original["revision_id"]) as reader:
        request = FXBarRequest(reader.bounds, 60, "bid", reader.bounds.end_us)
        assert [bar.quote_count for bar in reader.completed_bars(request)] == [4]


@pytest.mark.parametrize("mutation", ["tick", "manifest", "active"])
def test_verify_detects_substitution(tmp_path, mutation):
    root = tmp_path / "store"
    export = source(tmp_path / "export.csv", row("12:00:00.001"))
    result = fx_ticks.ingest(root, export, PROFILE)
    with sqlite3.connect(root / fx_ticks.DATABASE) as db:
        if mutation == "tick":
            with pytest.raises(sqlite3.IntegrityError, match="fx_ticks_immutable"):
                db.execute("UPDATE ticks SET bid=bid+1")
            db.execute("DROP TRIGGER ticks_UPDATE")
            db.execute("UPDATE ticks SET bid=bid+1")
        elif mutation == "manifest":
            db.execute("DROP TRIGGER revisions_UPDATE")
            db.execute("UPDATE revisions SET manifest=replace(manifest, 'source_bytes', 'bytes')")
        else:
            db.execute("DELETE FROM active")
    with pytest.raises(ValueError):
        fx_ticks.verify(root)
    if mutation == "tick":
        with pytest.raises(ValueError, match="fx_ticks_manifest_mismatch"):
            with fx_ticks.reader(root, result["revision_id"], raw=True):
                pytest.fail("substituted facts should not be available")


def test_shared_root_owner(tmp_path):
    root = tmp_path / "store"
    export = source(tmp_path / "export.csv", row("12:00:00.000"))
    with owner(root):
        with pytest.raises(ValueError, match="owned_by_app_or_headless"):
            fx_ticks.ingest(root, export, PROFILE)
    assert fx_ticks.ingest(root, export, PROFILE)["status"] == "imported"


def test_bars_and_reconcile_pinned_variant_a(tmp_path):
    root = tmp_path / "store"
    export = source(
        tmp_path / "ticks.csv",
        row("12:00:00.000"),
        row("12:00:00.000", "", "1.20005", 4),
        row("12:00:10.000", "1.20006", "", 2),
        row("12:01:00.000", "1.10000", "1.10003"),
        row("12:03:00.000", "1.20000", "1.20001"),
    )
    result = fx_ticks.ingest(root, export, PROFILE)
    m1_export = tmp_path / "m1.csv"
    m1_export.write_bytes(
        (fx_m1.HEADER + "\n").encode()
        + b"2025.01.06\t12:00:00\t1.20000\t1.20006\t1.20000\t1.20006\t3\t0\t1\n"
        + b"2025.01.06\t12:01:00\t1.10000\t1.10008\t1.09999\t1.10000\t2\t0\t3\n"
        + b"2025.01.06\t12:02:00\t1.20000\t1.20000\t1.20000\t1.20000\t1\t0\t3\n"
        + b"2025.01.06\t12:04:00\t1.20000\t1.20000\t1.20000\t1.20000\t1\t0\t3\n"
    )
    m1 = fx_m1.ingest(root, m1_export, PROFILE)
    with localcontext() as context:
        context.prec = 2
        with fx_ticks.reader(root, result["revision_id"]) as reader:
            expected = {
                "bid": ("1.20000", "1.20006", "1.20000", "1.20006"),
                "ask": ("1.20003", "1.20005", "1.20003", "1.20005"),
                "mid": ("1.200015", "1.200055", "1.200015", "1.200055"),
            }
            for basis, ohlc in expected.items():
                request = FXBarRequest(reader.bounds, 60, basis, utc(10, 1) + 1000, 1000)
                [bar] = list(reader.completed_bars(request))
                assert (bar.open, bar.high, bar.low, bar.close) == tuple(map(Decimal, ohlc))
                assert bar.available_at_us == utc(10, 1) + 1000
                assert (bar.min_spread_points, bar.max_spread_points) == (-1, 5)
                assert bar.nonpositive_spread_count == 1 and bar.coverage == "unknown"
        summary = fx_ticks.reconcile_stores(
            root, result["revision_id"], root, m1["series_id"], m1["revision_id"]
        )
    assert {
        key: summary[key]
        for key in (
            "compared_minutes",
            "matching_minutes",
            "different_minutes",
            "ticks_only_minutes",
            "m1_only_minutes",
            "max_difference_points",
            "different_ohlc_fields",
            "nonpositive_spread_minutes",
        )
    } == {
        "compared_minutes": 2,
        "matching_minutes": 1,
        "different_minutes": 1,
        "ticks_only_minutes": 1,
        "m1_only_minutes": 1,
        "max_difference_points": 8,
        "different_ohlc_fields": {"open": 0, "high": 1, "low": 1, "close": 0},
        "nonpositive_spread_minutes": 1,
    }
    run = subprocess.run(
        [
            sys.executable,
            str(CLI),
            "reconcile",
            "--root",
            str(root),
            "--revision",
            result["revision_id"],
            "--m1-root",
            str(root),
            "--m1-series",
            m1["series_id"],
            "--m1-revision",
            m1["revision_id"],
        ],
        capture_output=True,
        text=True,
        check=True,
    )
    assert json.loads(run.stdout) == summary


def test_cli_verify_missing_root_has_json_without_path(tmp_path):
    root = tmp_path / "missing"
    run = subprocess.run(
        [sys.executable, str(CLI), "verify", "--root", str(root)],
        capture_output=True,
        text=True,
    )
    assert run.returncode == 1
    assert json.loads(run.stdout) == {
        "pass": False,
        "status": "failed",
        "reason": "fx_ticks_store_missing",
    }
    assert not root.exists()


def test_closed_ticks_rejected_and_legacy_only_auditable(tmp_path, monkeypatch):
    root = tmp_path / "store"
    export = tmp_path / "ticks.csv"
    accepted = fx_ticks.ingest(root, source(export, row("12:00:00.000")), PROFILE)
    mixed = source(
        export,
        row("23:59:59.999", day="2025.01.05"),
        row("00:00:00.000"),
        row("00:01:00.000"),
    )
    with pytest.raises(ValueError, match="fx_m1_quotes_in_closed_session"):
        fx_ticks.ingest(root, mixed, PROFILE)
    assert fx_ticks.verify(root)["revisions"] == 1
    with monkeypatch.context() as patch:
        patch.setattr(fx_ticks, "_check_sessions", lambda *_: None)
        legacy = fx_ticks.ingest(root, mixed, PROFILE)
    assert legacy["parent"] == accepted["revision_id"]
    with fx_ticks.reader(root, legacy["revision_id"]) as reader:
        with pytest.raises(ValueError, match="fx_m1_quotes_in_closed_session"):
            reader.completed(reader.bounds, 60, study=True)
        raw = list(
            reader.completed_bars(FXBarRequest(reader.bounds, 60, "bid", reader.bounds.end_us))
        )
        assert len(raw) == 4


def test_tick_minutes_use_bid_changes_and_causal_gap_confirmation(tmp_path):
    root = tmp_path / "store"
    export = source(
        tmp_path / "ticks.csv",
        row("12:00:50.000"),  # partial edge, with a valid predecessor for 12:01
        row("12:01:00.000"),
        row("12:01:00.001", "1.20001", "", 2),
        *(row(f"12:01:00.{n:03}", "", "1.20005", 4) for n in range(2, 26)),
        row("12:03:00.000", "1.20002", "1.20005"),
        *(row(f"12:03:00.{n:03}", "", "1.20004", 4) for n in range(1, 25)),
        row("12:04:00.000", "1.20002", "1.20006"),
    )
    pin = fx_ticks.ingest(root, export, PROFILE)
    with fx_ticks.reader(root, pin["revision_id"]) as reader:
        bounds = TimeRange(utc(10, 0), utc(10, 5))
        assert [kind for _, kind in reader.quality(bounds)] == [
            "not_loaded",
            "complete",
            "quiet",
            "complete",
            "not_loaded",
        ]
        rows = reader.completed(bounds, 60)
        assert [bar.tick_count for bar in rows] == [None, 1, 0, 1, None]
        assert rows[1].bar.close == rows[2].bar.open == Decimal("1.20001")
        assert rows[2].bar.reasons == "no_ticks_flat"
        assert rows[2].available_at_us == utc(10, 4)
        assert reader.completed(TimeRange(utc(10, 2), utc(10, 3)), 60) == rows[2:3]


def test_reconcile_excludes_unloaded_minutes_and_returns_utc_runs(tmp_path):
    root = tmp_path / "store"
    export = tmp_path / "ticks.csv"
    fx_ticks.ingest(root, source(export, *(row(f"12:{n:02}:00.000") for n in (0, 1, 4))), PROFILE)
    ticks = fx_ticks.ingest(
        root, source(export, *(row(f"12:{n:02}:00.000") for n in (8, 10))), PROFILE
    )
    bars = tmp_path / "m1.csv"
    bars.write_text(
        fx_m1.HEADER
        + "\n"
        + "".join(
            f"{DAY}\t12:{n:02}:00\t1.20000\t1.20000\t1.20000\t1.20000\t1\t0\t3\n"
            for n in (0, 3, 4, 5, 6, 7, 8, 9, 10)
        ),
        encoding="ascii",
    )
    m1 = fx_m1.ingest(root, bars, PROFILE)
    summary = fx_ticks.reconcile_stores(
        root, ticks["revision_id"], root, m1["series_id"], m1["revision_id"]
    )
    assert (
        summary["compared_minutes"],
        summary["ticks_only_minutes"],
        summary["m1_only_minutes"],
    ) == (4, 1, 2)
    assert summary["ticks_only_intervals"] == [
        {"start_utc": "2025-01-06T10:01:00Z", "end_utc_exclusive": "2025-01-06T10:02:00Z"}
    ]
    assert summary["m1_only_intervals"] == [
        {"start_utc": "2025-01-06T10:03:00Z", "end_utc_exclusive": "2025-01-06T10:04:00Z"},
        {"start_utc": "2025-01-06T10:09:00Z", "end_utc_exclusive": "2025-01-06T10:10:00Z"},
    ]
    with fx_ticks.reader(root, ticks["revision_id"]) as reader:
        only_unloaded = reader.completed(TimeRange(utc(10, 5), utc(10, 8)), 60)
        assert [row.bar.reasons for row in only_unloaded] == ["not_loaded"] * 3


def test_year_limits_and_bounded_line_reads():
    class LineStream(BytesIO):
        def read(self, *args):
            pytest.fail("whole-file read")

        def readline(self, size=-1):
            assert size == fx_ticks_csv.MAX_LINE + 1
            return super().readline(size)

    assert fx_ticks_csv.MAX_ROWS == 25_000_000
    assert fx_ticks.MAX_FILE == fx_ticks_csv.MAX_FILE == 1024**3
    assert len(list(fx_ticks_csv.decode(LineStream(wire(row("12:00:00.000"))), PROFILE))) == 1


def test_terminated_import_preserves_previous_active_revision(tmp_path):
    root, export = tmp_path / "store", tmp_path / "export.csv"
    original = fx_ticks.ingest(
        root, source(export, row("12:00:00.000"), row("12:01:00.000")), PROFILE
    )
    source(export, row("12:01:00.000"), row("12:02:00.000"))
    # Terminate after ticks, manifest and minute seal have been written, before commit.
    script = """
import os, sys
from pathlib import Path
sys.path.insert(0, sys.argv[1])
from liqva import fx_m1, fx_ticks
derive = fx_ticks._derive_minutes
def terminate(*args, **kwargs):
    derive(*args, **kwargs)
    os._exit(23)
fx_ticks._derive_minutes = terminate
fx_ticks.ingest(Path(sys.argv[2]), Path(sys.argv[3]), fx_m1.Profile.mt5("EURUSD","MetaQuotes-Demo"))
"""
    child = subprocess.run(
        [
            sys.executable,
            "-I",
            "-c",
            script,
            str(CLI.parents[1] / "backend"),
            str(root),
            str(export),
        ],
        timeout=20,
    )
    assert child.returncode == 23
    assert fx_ticks.verify(root) == {"pass": True, "revisions": 1, "series": 1}
    with sqlite3.connect(root / fx_ticks.DATABASE) as db:
        assert db.execute("SELECT id FROM active JOIN revisions USING(seq)").fetchone() == (
            original["revision_id"],
        )
        assert db.execute("SELECT count(*) FROM minute_sets").fetchone() == (1,)
    assert fx_ticks.ingest(root, export, PROFILE)["parent"] == original["revision_id"]
