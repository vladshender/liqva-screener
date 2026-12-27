"""Saved runs of synthetic markets, and every trade of a run told by both engines."""

from contextlib import closing
from dataclasses import replace
from decimal import Decimal
import sqlite3
from uuid import UUID

from liqva import backtest_source, hypothesis_history as history
from liqva.domain.backtest.account import Account, Terms
from liqva.domain.backtest.engine import Engine, Rules, Signal
from liqva.domain.backtest.money import Costs, Pair, Sizing
from liqva.domain.backtest.ways import WAYS
from liqva.fx_hours import TradingHours
from liqva.hypothesis_run import pinned
from liqva.hypothesis_years import compute_any
from liqva.study_worker import encoded

MARKET = WAYS["market-one-target-v1"]
RECOUNTED = ("no_quote", "past_stop", "past_target", "spread")
FREE = Terms(Decimal(10**9), Sizing("lot", Decimal(1)), Costs(Decimal(0)), None, None)


def publish(data, req, number=1):
    """A run in the folder of the application, as the application itself would leave it."""
    identifier = str(UUID(int=number))
    stage = data / "hypotheses" / f".stage-{identifier}"
    stage.mkdir(parents=True)
    history.put(stage / "request.json", encoded(req.model_dump()))
    history.put(stage / "source.json", b"{}")
    compute_any(data / "fx-m1", req, stage)
    for marker in stage.glob("progress-*"):
        marker.unlink()
    sha = history.publish(stage, identifier)
    with closing(sqlite3.connect(data / backtest_source.DATABASE)) as db, db:
        db.execute(f"CREATE TABLE IF NOT EXISTS hypothesis_runs({history.RUN_DDL})")
        db.execute("INSERT INTO hypothesis_runs VALUES(?,?,?)", (identifier, sha, number))
    return identifier


def without_spread(quotes):
    def followed(bounds):
        bars, breaks = quotes.followed(bounds)
        return [replace(bar, spread=0) for bar in bars], breaks

    return replace(quotes, followed=followed)


def asked_again(line, signal, sign):
    """The same entry before research has refused it, if the refusal can be found again."""
    if line["reason"] not in RECOUNTED:
        return signal
    levels = (sign * int(line.get(key, 0)) for key in ("stop", "target"))
    return Signal(signal.id, signal.decision_us, *levels)


def followed(run, quotes, hours, signals):
    """Every trade in `research`, without costs and without the limits of an account."""
    pair = Pair(run.profile.symbol, run.profile.digits, run.profile.pip_points)
    parts = backtest_source.pieces(replace(run, signals=tuple(signals)), hours, "research")
    account = Account(pair, FREE, run.sign > 0, run.spans[0].start_us)
    engine = Engine(Rules("research"), account, MARKET, {}, backtest_source.evenings(run.spans))
    through = run.request.chosen.plan.through_close
    for number, part in enumerate(parts, 1):
        market = backtest_source.minutes(run, quotes, hours, part.span, through)
        engine.run(market, part.signals, number == len(parts))
    assert engine.failed is None and not engine.open
    return engine, account


def told(trade, sign):
    """A trade as evidence tells it, besides the price it was entered at."""
    [done] = trade.exits
    cause = trade.limit.cause if done.kind == "unknown" else None
    known = done.price is not None
    return {
        "end": done.kind,
        "minute_us": done.time_us,
        "price": sign * done.price if known else None,
        "points": done.price - trade.price if known else None,
        "doubtful": "both" in trade.marks,
        **({} if cause is None else {"cause": cause}),
    }


def read(result):
    """Numbers of evidence are written as text."""
    return {
        key: int(value) if key in ("minute_us", "price", "points") and value is not None else value
        for key, value in result.items()
    }


def differences(data, identifier):
    """How many entries, trades and refusals were compared, and everything that is not equal."""
    run = backtest_source.saved_run(data, identifier)
    lines = {line["candidate"]: line for line in backtest_source.evidence(data, identifier)}
    hours = TradingHours(run.profile, run.spans[0].start_us)
    sign, found = run.sign, []
    everyone = [asked_again(lines[signal.id], signal, sign) for signal in run.signals]
    with pinned(data / "fx-m1", run.request) as (_, quotes):
        net, account = followed(run, quotes, hours, everyone)
        taken = [signal for signal in run.signals if signal.refused is None]
        gross, _ = followed(run, without_spread(quotes), hours, taken)

    def compare(key, name, ours, theirs):
        if ours != theirs:
            found.append((key, name, ours, theirs))

    refused = {signal.id: reason for signal, reason in net.skipped}
    compare(
        None,
        "refusals",
        refused,
        {key: line["reason"] for key, line in lines.items() if line["reason"] is not None},
    )
    compare(None, "gross refusals", gross.skipped, [])
    by_net, by_gross = ({trade.signal.id: trade for trade in e.trades} for e in (net, gross))
    traded = {key: line for key, line in lines.items() if line["reason"] is None}
    compare(None, "trades", set(by_net), set(traded))
    compare(None, "gross trades", set(by_gross), set(traded))
    money = Decimal(0)
    for key, line in traded.items():
        after, before = by_net[key], by_gross[key]
        bid, spread = sign * int(line["price"]), int(line["spread"])
        for name, trade, paid in (("net", after, spread), ("gross", before, 0)):
            compare(key, f"{name} entry", trade.time_us, int(line["entry_us"]))
            compare(key, f"{name} price", trade.price, bid + (paid if sign > 0 else 0))
            compare(key, name, told(trade, sign), read(line[name]))
        compare(key, "nights", after.nights, int(line["nights"]))
        points = told(after, sign)["points"]
        if points is not None and run.profile.symbol.endswith("USD"):
            # One lot of 100 000 units: a point of five digits is one dollar.
            compare(key, "money", account.money[after.number].net, Decimal(points))
            money += points
    if run.profile.symbol.endswith("USD"):
        compare(None, "balance", account.book.balance - FREE.balance, money)
    return {"entries": len(lines), "trades": len(traded), "refused": len(refused)}, found
