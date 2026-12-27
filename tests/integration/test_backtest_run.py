"""A backtest of a saved synthetic run: its files, its money and everything it must refuse."""

from collections import Counter
from decimal import Decimal
import hashlib
import json
from pathlib import Path
import sqlite3
import subprocess
import sys

import pytest

from liqva import backtest_run, backtest_source, fx_study, hypothesis_history as history
from liqva import hypothesis_run
from liqva.backtest_request import BacktestRequest
from liqva.domain.v2 import TimeRange
from tests.integration.backtest_runs import publish
from tests.integration.long_market import FVG, SWEEP, store, two_files, wall
from tests.integration.test_trade_runs import YEARS, asked
from tests.integration.trade_market import HOLD, READY, offer, with_spread
from tests.unit.test_fx_m1 import us

ROOT = Path(__file__).resolve().parents[2]
FILES = {
    "request.json",
    "result.json",
    "trades.jsonl",
    "skipped.jsonl",
    "book.jsonl",
    "curve.jsonl",
    "manifest.json",
}


@pytest.fixture(scope="module")
def place(tmp_path_factory):
    """One market with a run on both years, and one for a trade held over weekends."""
    root = tmp_path_factory.mktemp("backtest-run")
    store(root, *(with_spread(data) for data in two_files()))
    with pytest.MonkeyPatch.context() as patch:
        years(patch)
        both = asked(root / "fx-m1", SWEEP, "short", READY[1], years=[2024, 2025])
        runs = {"years": publish(root, both, 1)}
        offer(patch, HOLD)
        runs["hold"] = publish(root, asked(root / "fx-m1", FVG, "long", HOLD.id), 2)
    return root, runs


def years(patch):
    for module in (hypothesis_run, backtest_source):
        patch.setattr(module, "year_range", YEARS.__getitem__)
    patch.setattr(fx_study, "MIN_COVERAGE", 50)


@pytest.fixture
def two_years(monkeypatch):
    years(monkeypatch)


def request(identifier, **values):
    return BacktestRequest.model_validate_json(json.dumps({"run_id": identifier, **values}))


def lines(directory, name):
    return [json.loads(line) for line in (directory / name).read_bytes().splitlines()]


def test_the_files_of_a_backtest_agree_with_each_other(place, two_years, tmp_path):
    root, runs = place
    asked_for = request(runs["years"])
    sha = backtest_run.write(backtest_run.compute(root, asked_for), tmp_path / "one")
    assert {path.name for path in (tmp_path / "one").iterdir()} == FILES
    raw = (tmp_path / "one" / "manifest.json").read_bytes()
    assert hashlib.sha256(raw).hexdigest() == sha
    manifest = json.loads(raw)
    for name, expected in manifest["files"].items():
        assert hashlib.sha256((tmp_path / "one" / name).read_bytes()).hexdigest() == expected
    result = json.loads((tmp_path / "one" / "result.json").read_bytes())
    assert manifest["fingerprint"] == result["fingerprint"]
    assert json.loads((tmp_path / "one" / "request.json").read_bytes()) == asked_for.model_dump()
    trades, skipped = (lines(tmp_path / "one", f"{n}.jsonl") for n in ("trades", "skipped"))
    book, curve = (lines(tmp_path / "one", f"{n}.jsonl") for n in ("book", "curve"))
    # Every entry of research is a trade or has one reason.
    saved = list(backtest_source.evidence(root, runs["years"]))
    names = [t["signal"] for t in trades] + [s["signal"] for s in skipped]
    assert sorted(names) == sorted(line["candidate"] for line in saved)
    signals = result["signals"]
    assert signals["total"] == len(saved) and signals["trades"] == len(trades) > 20
    counted = Counter(s["reason"] for s in skipped)
    assert {row["reason"]: row["count"] for row in signals["skipped"]} == counted
    assert counted["position_open"] and all(row["text"] for row in signals["skipped"])
    # Money: the book, the trades, the curve and the result say the same to the cent.
    account, start = result["account"], Decimal(10_000)
    moved = sum(Decimal(row["amount"]) for row in book)
    assert start + moved == Decimal(account["end"]) == Decimal(book[-1]["balance"])
    assert Decimal(curve[-1]["balance"]) == Decimal(account["end"])
    assert Decimal(curve[0]["balance"]) == start
    assert sum(Decimal(t["money"]["net"]) for t in trades) == moved
    assert not result["open"] and Decimal(result["figures"]["net"]) == moved
    for key in ("commission", "slippage", "spread"):
        assert Decimal(account["costs"][key]) == sum(Decimal(t["money"][key]) for t in trades) > 0
    assert sum(int(row["trades"]) for row in result["figures"]["months"]) == len(trades)
    assert {row["period"] for row in result["figures"]["years"]} == {"2024", "2025"}
    # The numbers of a short trade are those that were quoted.
    first = trades[0]
    assert first["target"] < first["entry"]["price"] < first["stop"]
    assert first["entry"]["price"] == first["entry"]["quote"] - 3
    # What a reader has to know is there, also about the swap that nobody has told.
    assert account["costs"]["swap"] is None and all(t["money"]["swap"] is None for t in trades)
    assert any(f"Оплачуваних ночей: {account['nights']}." in text for text in result["limits"])
    assert [row["minutes"] > 0 for row in result["data"]] == [True, True]
    assert sum(row["gaps"] for row in result["data"]) > 0


def test_the_same_request_gives_the_same_bytes(place, two_years, tmp_path):
    root, runs = place
    for name in ("one", "two"):
        backtest_run.write(backtest_run.compute(root, request(runs["years"])), tmp_path / name)
    for file in FILES:
        assert (tmp_path / "one" / file).read_bytes() == (tmp_path / "two" / file).read_bytes()
    with pytest.raises(ValueError, match="backtest_folder_exists"):
        backtest_run.write(backtest_run.compute(root, request(runs["years"])), tmp_path / "two")
    assert {path.name for path in tmp_path.iterdir()} == {"one", "two"}


def test_research_has_trades_but_no_money(place, two_years):
    root, runs = place
    found = backtest_run.compute(root, request(runs["years"], mode="research"))
    saved = [x for x in backtest_source.evidence(root, runs["years"]) if x["reason"] is None]
    assert set(found.lines) == {"trades.jsonl", "skipped.jsonl"}
    result = found.result
    assert result["account"] is None and result["unit"] == "points"
    assert len(found.lines["trades.jsonl"]) == len(saved)
    known = [int(x["net"]["points"]) for x in saved if x["net"]["points"] is not None]
    assert Decimal(result["figures"]["net"]) == sum(known)
    assert result["figures"]["trades"] == len(known)
    by_name = {x["candidate"]: x for x in saved}
    for trade in found.lines["trades.jsonl"]:
        line = by_name[trade["signal"]]
        points = line["net"]["points"]
        risk = abs(int(line["price"]) - int(line["stop"]))
        assert trade["points"] == (None if points is None else int(points))
        if points is not None:
            assert abs(Decimal(trade["r"]) - Decimal(points) / risk) <= Decimal("0.00005")


def test_an_account_goes_on_into_the_next_year(place, two_years, monkeypatch):
    """A trade open at the New Year is unknown to research, but not to an account."""
    root, _ = place
    offer(monkeypatch, HOLD)
    identifier = publish(root, asked(root / "fx-m1", FVG, "long", HOLD.id, years=[2024, 2025]), 3)
    many = {"places": 100, "leverage": 1000, "sizing": {"kind": "lot", "value": "0.01"}}
    found = backtest_run.compute(root, request(identifier, account=many))
    crossing = [
        trade
        for trade in found.lines["trades.jsonl"]
        if int(trade["entry"]["time_us"])
        < YEARS[2025].start_us
        <= int(trade["exits"][-1]["time_us"])
    ]
    assert crossing and {t["exits"][-1]["kind"] for t in crossing} <= {"stop", "target", "time"}
    names = {trade["signal"] for trade in crossing}
    saved = [x for x in backtest_source.evidence(root, identifier) if x["candidate"] in names]
    assert {(x["net"]["end"], x["net"].get("cause")) for x in saved} == {("unknown", "period_end")}


def test_a_year_that_was_not_chosen_is_a_hole(place, two_years, monkeypatch, tmp_path):
    """What is open before it is closed by the last known price, and the account goes on."""
    root, runs = place
    cut = {
        2024: TimeRange(YEARS[2024].start_us, us(2024, 12, 12, 13)),
        2025: TimeRange(us(2025, 1, 6), YEARS[2025].end_us),
    }
    for module in (hypothesis_run, backtest_source):
        monkeypatch.setattr(module, "year_range", cut.__getitem__)
    offer(monkeypatch, HOLD)
    identifier = publish(root, asked(root / "fx-m1", FVG, "long", HOLD.id, years=[2024, 2025]), 4)
    found = backtest_run.compute(root, request(identifier))
    trades = found.lines["trades.jsonl"]
    ended = [t for t in trades if t["exits"][-1]["kind"] == "data_end"]
    assert [t["marks"].count("data_end") for t in ended] == [1] * len(ended) and len(ended) <= 1
    assert ended, "no trade was open before the hole"
    assert int(ended[0]["exits"][-1]["time_us"]) < cut[2024].end_us
    assert any(int(t["entry"]["time_us"]) >= cut[2025].start_us for t in trades)
    marks = {row["mark"]: row["count"] for row in found.result["marks"]}
    assert marks["data_end"] == 1


def test_a_swap_is_taken_when_it_is_known(place, two_years, monkeypatch):
    root, runs = place
    offer(monkeypatch, HOLD)
    without = backtest_run.compute(root, request(runs["hold"])).result
    swap = {"swap": {"long": "-7", "short": "2"}, "sizing": {"kind": "lot", "value": "0.1"}}
    found = backtest_run.compute(root, request(runs["hold"], account=swap))
    paid = [row for row in found.lines["book.jsonl"] if row["kind"] == "swap"]
    nights = found.result["account"]["nights"]
    # Seven points of a tenth of a lot are 70 cents for a night.
    assert nights and sum(Decimal(row["amount"]) for row in paid) == Decimal("-0.70") * nights
    assert Decimal(found.result["account"]["costs"]["swap"]) == Decimal("-0.70") * nights
    assert not any("Своп не задано" in text for text in found.result["limits"])
    assert any("Своп не задано" in text for text in without["limits"])


def test_a_trade_that_could_not_leave_before_the_closure_fails_the_run(
    tmp_path, two_years, monkeypatch
):
    """The last minutes of a Friday are missing, so an intraday trade had nowhere to go."""
    closure = us(2024, 12, 13, 22)
    kept = []
    for data in two_files():
        header, *rows = with_spread(data).split(b"\r\n")
        # Athens is two hours ahead.
        gone = (b"2024.12.13\t23:", b"2024.12.13\t22:")
        rows = [row for row in rows if row and not row.startswith(gone)]
        kept.append(b"\r\n".join([header, *rows, b""]))
    store(tmp_path, *kept)
    failed = 0
    for number, setup in enumerate((FVG, SWEEP), 1):
        for more, side in enumerate(("long", "short")):
            req = asked(tmp_path / "fx-m1", setup, side, READY[2])
            identifier = publish(tmp_path, req, 10 * number + more)
            found = backtest_run.compute(tmp_path, request(identifier))
            if found.result["state"] == "finished":
                continue
            failed += 1
            result = found.result
            assert result["failure"]["closure_us"] == str(closure)
            assert "figures" not in result and "account" not in result
            broken = found.lines["trades.jsonl"][result["failure"]["trade"] - 1]
            assert broken["open_lots"] == broken["lots"] and not broken["exits"]
            reasons = Counter(row["reason"] for row in found.lines["skipped.jsonl"])
            assert reasons["run_failed"]
    assert failed


def test_a_period_without_a_spread_is_refused(tmp_path, two_years):
    """One year without costs would make the whole account better than it was."""
    first, second = two_files()
    header, *rows = second.split(b"\r\n")
    edge = wall(YEARS[2025].start_us)
    old = b"\r\n".join([header, *(row for row in rows if row and row[:16] < edge), b""])
    new = b"\r\n".join([header, *(row for row in rows if row[:16] >= edge), b""])
    store(tmp_path, with_spread(first), with_spread(old), new)
    req = asked(tmp_path / "fx-m1", SWEEP, plan=READY[0], years=[2024, 2025])
    identifier = publish(tmp_path, req)
    for mode in ("account", "research"):
        with pytest.raises(ValueError, match="backtest_data_without_spread"):
            backtest_run.compute(tmp_path, request(identifier, mode=mode))


def test_a_changed_series_is_refused(tmp_path, two_years):
    store(tmp_path, with_spread(two_files()[0]))
    end = us(2024, 12, 13, 22)
    identifier = publish(tmp_path, asked(tmp_path / "fx-m1", end=end))
    assert backtest_run.compute(tmp_path, request(identifier)).result["state"] == "finished"
    with sqlite3.connect(next((tmp_path / "fx-m1").glob("*.sqlite3"))) as db:
        for (name,) in db.execute("SELECT name FROM sqlite_master WHERE type='trigger'").fetchall():
            db.execute(f"DROP TRIGGER {name}")
        db.execute("UPDATE bars SET close=close+1 WHERE time_us=(SELECT max(time_us) FROM bars)")
    db.close()
    with pytest.raises(ValueError, match="fx_m1_manifest_mismatch"):
        backtest_run.compute(tmp_path, request(identifier))


def test_the_command_writes_a_folder_or_says_why_not(tmp_path):
    data = tmp_path / "data"
    store(data, with_spread(two_files()[0]))
    identifier = publish(data, asked(data / "fx-m1", end=us(2024, 12, 13, 22)))
    parameters = tmp_path / "parameters.json"
    parameters.write_text(json.dumps({"account": {"balance": "5000"}}), encoding="utf8")

    def run(run_id, out):
        return subprocess.run(
            [
                *(sys.executable, "-B", str(ROOT / "scripts" / "backtest.py")),
                *("--data", str(data), "--run", run_id, "--out", str(out)),
                *("--parameters", str(parameters)),
            ],
            capture_output=True,
            encoding="utf8",
            check=False,
        )

    done = run(identifier, tmp_path / "out")
    assert done.returncode == 0, done.stderr
    assert "Баланс: 5000.00" in done.stdout and "заробляє" not in done.stdout
    assert {path.name for path in (tmp_path / "out").iterdir()} == FILES
    again = run(identifier, tmp_path / "out")
    assert again.returncode == 1 and "backtest_folder_exists" in again.stderr
    unknown = run("10000000-0000-4000-8000-000000000000", tmp_path / "other")
    assert unknown.returncode == 1 and "backtest_unknown_run" in unknown.stderr
    # A file for another run, or no object at all, is not silently taken for this one.
    for text in (json.dumps({"run_id": "10000000-0000-4000-8000-000000000000"}), "[]"):
        parameters.write_text(text, encoding="utf8")
        wrong = run(identifier, tmp_path / "other")
        assert (wrong.returncode, wrong.stderr.count("backtest_parameters")) == (1, 1), wrong.stderr
    assert not (tmp_path / "other").exists()


def test_no_word_promises_a_profit(place, two_years):
    root, runs = place
    text = json.dumps(backtest_run.compute(root, request(runs["years"])).result, ensure_ascii=False)
    assert "заробля" not in text and "історія одного набору входів" in text
    assert history.TRADES_FILE not in text
