"""One backtest from a saved run to a folder of files that names everything it was made of.

The same run and the same numbers always give the same bytes: there is no clock, no machine and no
order of a dictionary in them. A folder appears whole or not at all.
"""

import argparse
from bisect import bisect_left
from collections import Counter
from collections.abc import Iterable, Iterator, Sequence
from dataclasses import dataclass, field
from datetime import date, datetime, timedelta, timezone
from decimal import Decimal
from fractions import Fraction
import hashlib
import json
from pathlib import Path
import shutil
import sys
from typing import Any
from uuid import uuid4

from liqva import backtest_source as source, hypothesis_history as history
from liqva.backtest_request import BacktestRequest, DayChoice
from liqva.crypto_ingest import safe_directory, sync_directory
from liqva.domain.backtest.account import Account
from liqva.domain.backtest.engine import MARKS, SKIPPED, Desk, Engine, Exit, Rules, Trade
from liqva.domain.backtest.figures import EMPTY, Row, figures, told
from liqva.domain.backtest.valuation import Drawdown, Fall
from liqva.domain.trade import Minutes
from liqva.domain.v2 import TimeRange
from liqva.fx_calendar import zone_info
from liqva.hypothesis_context import CONDITION, OUTSIDE_HOURS
from liqva.hypothesis_run import pinned
from liqva.hypothesis_trades import reasons
from liqva.study_worker import encoded

FORMAT = "fx-backtest-v1"
RULES = "fx-backtest-core-v1"  # Another order of events or another formula is another version.
REQUEST, RESULT = "request.json", "result.json"
EXITS = {
    "stop": "Стоп",
    "target": "Ціль",
    "partial": "Частина за рівнем",
    "time": "Строк угоди вийшов",
    "market_closed": "Перед закриттям ринку",
    "data_end": "Кінець даних",
    "account_stopped": "На рахунку не лишилося грошей",
    "unknown": "Невідомо",
}
ALWAYS = (
    "Це історія одного набору входів. Чи є в них перевага, показує дослідження, а не ця сума.",
    "Спред кожної хвилини — найменший за неї з файлу, тому справжні витрати більші.",
    "Порядок цін усередині хвилини невідомий: коли від нього щось залежить, узято гірший.",
)


@dataclass
class Outcome:
    """Everything a backtest has found, before it is written."""

    result: dict[str, Any]
    lines: dict[str, list[dict[str, Any]]] = field(default_factory=dict)


def fingerprint(request: BacktestRequest, manifest_sha256: str) -> str:
    """The name of a calculation: the rules, the numbers, and the run with its series."""
    named = {"rules": RULES, "request": request.model_dump(), "run": manifest_sha256}
    return hashlib.sha256(encoded(named)).hexdigest()


def day_starts(day: DayChoice, spans: Iterable[TimeRange]) -> list[int]:
    """Every beginning of a day from before a period to after it.

    A time that the clocks repeat is taken once, by the first of the two; one that they skip is
    taken an hour later.
    """
    zone, found = zone_info(day.zone), set()
    for span in spans:
        first, last = (
            datetime.fromtimestamp(at // 1_000_000, timezone.utc).astimezone(zone).date()
            for at in (span.start_us, span.end_us)
        )
        for number in range(-1, (last - first).days + 2):
            at: date = first + timedelta(days=number)
            wall = datetime(at.year, at.month, at.day, *divmod(day.minute, 60), tzinfo=zone)
            found.add(int(wall.timestamp()) * 1_000_000)
    return sorted(found)


def _wire(value: Any, stamp: bool = False) -> Any:
    """Money, lots and moments are written as text; points and counts are whole numbers."""
    if isinstance(value, dict):
        return {key: _wire(item, key.endswith("_us")) for key, item in value.items()}
    if isinstance(value, (list, tuple)):
        return [_wire(item) for item in value]
    if isinstance(value, Decimal):
        return format(value, "f")
    return str(value) if stamp and value is not None else value


@dataclass
class _Run:
    """The state of one calculation and how it is told."""

    run: source.SavedRun
    request: BacktestRequest
    engine: Engine
    account: Account | None
    data: list[dict[str, Any]] = field(default_factory=list)

    @property
    def sign(self) -> int:
        return self.run.sign

    # Lines.

    def _exit(self, done: Exit) -> dict[str, Any]:
        sign = self.sign
        return {
            "time_us": done.time_us,
            "moment": done.moment,
            "kind": done.kind,
            "lots": done.lots,
            "quote": None if done.quote is None else sign * done.quote,
            "price": None if done.price is None else sign * done.price,
            "spread": done.spread,
        }

    def _trade(self, trade: Trade) -> dict[str, Any]:
        sign, signal = self.sign, trade.signal
        line = {
            "number": trade.number,
            "signal": signal.id,
            "decision_us": signal.decision_us,
            "order": trade.order,
            "entry": {
                "time_us": trade.time_us,
                "moment": trade.moment,
                "quote": sign * trade.quote,
                "price": sign * trade.price,
                "spread": trade.spread,
            },
            "stop": sign * signal.stop,
            "target": sign * signal.target,
            "last_stop": sign * trade.stop,
            "lots": trade.lots,
            "open_lots": trade.left,
            "exits": [self._exit(done) for done in trade.exits],
            "nights": trade.nights,
            "swap_nights": trade.swap_nights,
            "marks": sorted(trade.marks),
        }
        if self.account is None:
            points = _points(trade)
            r = None if points is None else Fraction(points, _risk(trade, sign))
            return {**line, "points": points, "r": None if r is None else told(r, 4)}
        money = self.account.money[trade.number]
        return {
            **line,
            "money": {
                "risk": money.risk,
                "net": money.net,
                "commission": money.commission,
                "swap": None if self.account.terms.costs.swap is None else money.swap,
                "spread": money.spread,
                "slippage": money.slippage,
            },
            "r": told(Fraction(money.net) / Fraction(money.risk), 4)
            if trade.closed and money.risk
            else None,
        }

    def lines(self) -> dict[str, list[dict[str, Any]]]:
        account, engine = self.account, self.engine
        found = {
            "trades.jsonl": [self._trade(trade) for trade in engine.trades],
            "skipped.jsonl": [
                {"signal": signal.id, "decision_us": signal.decision_us, "reason": reason}
                for signal, reason in engine.skipped
            ],
        }
        if account is not None:
            found["book.jsonl"] = [row._asdict() for row in account.book.rows]
            found["curve.jsonl"] = [
                {"time_us": at, "balance": value} for at, value in account.curve
            ]
        return found

    # Numbers.

    def rows(self) -> list[Row]:
        """Closed trades with a known end, by the moment they were closed."""
        rows = []
        for trade in self.engine.trades:
            if not trade.closed:
                continue
            if self.account is not None:
                money = self.account.money[trade.number]
                net = Fraction(money.net)
                r = net / Fraction(money.risk) if money.risk else None
            else:
                points = _points(trade)
                if points is None:
                    continue
                net, r = Fraction(points), Fraction(points, _risk(trade, self.sign))
            rows.append(
                (trade.exits[-1].time_us, trade.number, Row(trade.exits[-1].time_us, net, r))
            )
        return [row for _, _, row in sorted(rows, key=lambda item: item[:2])]

    def _signals(self) -> dict[str, Any]:
        engine, plan = self.engine, self.run.request.chosen
        assert plan is not None
        names = {**OUTSIDE_HOURS, **CONDITION, **reasons(plan.plan), **SKIPPED}
        counts = Counter(reason for _, reason in engine.skipped)
        return {
            "total": len(self.run.signals),
            "trades": len(engine.trades),
            "skipped": [
                {"reason": key, "text": text, "count": counts[key]}
                for key, text in names.items()
                if counts[key]
            ],
        }

    def _account(self, account: Account) -> dict[str, Any]:
        """The money of a whole run, with what an unfinished trade has cost already."""
        start = account.terms.balance
        profit = account.book.balance - start
        parts = list(account.money.values())
        worst = account.days.worst

        def total(name: str) -> Decimal:
            return sum((getattr(part, name) for part in parts), Decimal("0.00"))

        return {
            "start": told(start),
            "end": told(account.book.balance),
            "profit": told(profit),
            "profit_percent": told(100 * Fraction(profit) / Fraction(start), 4),
            "costs": {
                **{key: told(total(key)) for key in ("commission", "slippage", "spread")},
                "swap": None if account.terms.costs.swap is None else told(total("swap")),
            },
            "nights": sum(trade.swap_nights for trade in self.engine.trades),
            "drawdown_by_balance": _drawdown(account.by_balance),
            "drawdown_by_value": _drawdown(account.by_value),
            "worst_day": {
                "start_us": worst.start_us,
                "start": told(worst.start),
                "low": told(worst.low),
                "drop": told(worst.drop),
                "drop_percent": told(100 * Fraction(worst.drop) / Fraction(worst.start), 4),
            }
            if worst.drop
            else None,
            "stopped_us": account.stopped_us,
        }

    def _open(self) -> list[dict[str, Any]]:
        """Positions the data end with: they are valued, but they are not trades yet."""
        last, account = self.engine.before, self.account
        if account is None or last is None:
            return []
        return [
            {
                "number": trade.number,
                "lots": trade.left,
                "known_us": last.time_us,
                "price": self.sign * last.close,
                "value": account.worth(trade, last),
                "paid": account.money[trade.number].net,
            }
            for trade in self.engine.open
        ]

    def _limits(self) -> list[str]:
        """What a reader has to know before believing a number."""
        found = list(ALWAYS)
        if self.account is None:
            return [
                *found,
                "Режим дослідження: кожна угода окремо, без рахунку, комісії, прослизання й свопу.",
            ]
        choice = self.request.account
        assert choice is not None
        found.append(
            f"Прослизання припущене: {choice.slippage_pips} піпса на ринковий вхід, вхід на пробій, "
            "стоп і вихід за часом, однаково за будь-якого ринку й лота."
        )
        if choice.swap is None:
            nights = sum(trade.swap_nights for trade in self.engine.trades)
            found.append(f"Своп не задано, тому його не віднято. Оплачуваних ночей: {nights}.")
        found.append(
            "Рахунок перевірено раз на хвилину. Вимоги брокера до маржі відкритої позиції не враховано."
        )
        return found

    def result(self) -> dict[str, Any]:
        engine, account, run = self.engine, self.account, self.run
        broken = engine.failed
        marks = Counter(mark for trade in engine.trades for mark in trade.marks)
        kinds: Counter[str] = Counter(d.kind for trade in engine.trades for d in trade.exits)
        value: dict[str, Any] = {
            "format": FORMAT,
            "rules": RULES,
            "fingerprint": fingerprint(self.request, run.manifest_sha256),
            "state": "finished" if broken is None else "failed",
            "request": self.request.model_dump(),
            "run": {
                "id": run.id,
                "manifest_sha256": run.manifest_sha256,
                "symbol": run.profile.symbol,
                "request": run.request.model_dump(),
            },
            "data": self.data,
            "limits": self._limits(),
            "signals": self._signals(),
            "exits": [
                {"kind": key, "text": text, "count": kinds[key]}
                for key, text in EXITS.items()
                if kinds[key]
            ],
            "marks": [
                {"mark": key, "text": text, "count": marks[key]}
                for key, text in MARKS.items()
                if marks[key]
            ],
        }
        if broken is not None:
            # Its files stay for whoever looks for the reason; its sums would mean nothing.
            why = "До закриття ринку не було жодної ціни, щоб вийти: правило угоди порушено"
            return {
                **value,
                "failure": {"trade": broken.trade, "closure_us": broken.closure_us, "text": why},
            }
        numbers = figures(self.rows())
        return {
            **value,
            "unit": "points" if account is None else "usd",
            "figures": numbers,
            "empty_reasons": {key: EMPTY[key] for key in sorted(set(numbers["empty"].values()))},
            "account": None if account is None else self._account(account),
            "open": self._open(),
        }


def _points(trade: Trade) -> int | None:
    """Of a trade of research, which is left once and as a whole."""
    price = trade.exits[-1].price if trade.exits else None
    return None if price is None else price - trade.price


def _risk(trade: Trade, sign: int) -> int:
    """1R as research counts it: from the first Bid to the stop."""
    bid = trade.price - trade.spread if sign > 0 else trade.price
    return bid - trade.signal.stop


def _drawdown(found: Drawdown) -> dict[str, Any]:
    def described(fall: Fall) -> dict[str, Any] | None:
        if not fall.drop:
            return None
        return {
            "peak": told(fall.peak),
            "peak_us": fall.peak_us,
            "low": told(fall.low),
            "low_us": fall.low_us,
            "drop": told(fall.drop),
            "drop_percent": told(100 * Fraction(fall.drop) / Fraction(fall.peak), 4),
        }

    return {
        "largest_in_money": described(found.money),
        "largest_in_percent": described(found.percent),
    }


def _described(span: TimeRange, minutes: Minutes) -> dict[str, Any]:
    """What there is of one period: a spread of zero makes a year look better than it was."""
    first, end = (bisect_left(minutes.times, at) for at in (span.start_us, span.end_us))
    kinds = Counter(kind for at, kind in minutes.breaks if span.start_us <= at < span.end_us)
    free = sum(not spread for spread in minutes.spreads[first:end])
    return {
        "start_us": span.start_us,
        "end_us": span.end_us,
        "minutes": end - first,
        "minutes_without_spread": free,
        "gaps": kinds["gap"],
        "not_loaded": kinds["not_loaded"],
    }


def compute(root: Path, request: BacktestRequest) -> Outcome:
    """`root` is the folder of the application; it is only read."""
    run = source.saved_run(root, request.run_id)
    profile, way, choice = run.profile, request.way.way, request.account
    plan = run.request.chosen
    assert plan is not None
    rules, account = Rules("research"), None
    if choice is not None:
        rules = choice.rules(profile.pip_points)
        pair = choice.pair(profile.symbol, profile.digits, profile.pip_points)
        days = day_starts(choice.day, run.spans)
        account = Account(pair, choice.terms(), run.sign > 0, run.spans[0].start_us, days)
    evenings = source.evenings(run.spans)
    numbers = request.way.parameters.model_dump()
    engine = Engine(rules, Desk() if account is None else account, way, numbers, evenings)
    told_run = _Run(run, request, engine, account)
    hours = source.trading_hours(profile, run.spans)
    parts = source.pieces(run, hours, request.mode)
    through = plan.plan.through_close or way.through_close
    with pinned(root / source.SERIES, run.request) as (_, quotes):
        for number, part in enumerate(parts, 1):
            minutes = source.minutes(run, quotes, hours, part.span, through)
            for span in run.spans:
                if part.span.start_us <= span.start_us < part.span.end_us:
                    described = _described(span, minutes)
                    # A file without a spread says nothing about costs; a zero would be a lie.
                    if described["minutes"] == described["minutes_without_spread"] != 0:
                        raise ValueError("backtest_data_without_spread")
                    told_run.data.append(described)
            engine.run(minutes, part.signals, number == len(parts))
    return Outcome(_wire(told_run.result()), _wire(told_run.lines()))


def write(outcome: Outcome, directory: Path) -> str:
    """A new folder with every file and a manifest of them; the hash of the manifest."""
    directory = safe_directory(directory)
    if directory.exists():
        raise ValueError("backtest_folder_exists")
    directory.parent.mkdir(parents=True, exist_ok=True)
    files = {
        REQUEST: encoded(outcome.result["request"]),
        RESULT: encoded(outcome.result),
        **{
            name: b"".join(encoded(line) + b"\n" for line in lines)
            for name, lines in outcome.lines.items()
        },
    }
    hashes = {name: hashlib.sha256(raw).hexdigest() for name, raw in files.items()}
    print_of = outcome.result["fingerprint"]
    manifest = encoded({"format": FORMAT, "fingerprint": print_of, "files": hashes})
    stage = directory.with_name(f".{directory.name}.{uuid4().hex}")
    stage.mkdir()
    try:
        for name, raw in {**files, history.MANIFEST: manifest}.items():
            history.put(stage / name, raw)
        sync_directory(stage)
        stage.rename(directory)
    except BaseException:
        shutil.rmtree(stage, ignore_errors=True)
        raise
    sync_directory(directory.parent)
    return hashlib.sha256(manifest).hexdigest()


def _short(result: dict[str, Any]) -> Iterator[str]:
    """What a person sees after a run; everything else is in the files."""
    yield f"Стан: {result['state']}. Відбиток: {result['fingerprint']}"
    signals = result["signals"]
    yield f"Входів: {signals['total']}. Угод: {signals['trades']}."
    for row in signals["skipped"]:
        yield f"  Пропущено {row['count']}: {row['text']}"
    if result["state"] == "failed":
        yield result["failure"]["text"]
        return
    if (account := result["account"]) is not None:
        yield f"Баланс: {account['start']} → {account['end']} USD ({account['profit_percent']}%)."
        for name, key in (("за балансом", "balance"), ("за відкритою позицією", "value")):
            fall = account[f"drawdown_by_{key}"]["largest_in_percent"]
            yield f"Найбільша просадка {name}: {fall['drop_percent'] if fall else 0}%."
    yield from result["limits"]


def main(arguments: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Backtest of the entries of one saved run.")
    parser.add_argument("--data", type=Path, required=True, help="folder of the application")
    parser.add_argument("--run", required=True, help="id of a saved run with trades")
    parser.add_argument("--out", type=Path, required=True, help="a new folder for the result")
    parser.add_argument("--parameters", type=Path, help="JSON with mode, way and account")
    asked = parser.parse_args(arguments)
    try:
        given = {} if asked.parameters is None else json.loads(asked.parameters.read_bytes())
        if not isinstance(given, dict) or given.get("run_id", asked.run) != asked.run:
            raise ValueError("backtest_parameters")
        request = BacktestRequest.model_validate_json(encoded({**given, "run_id": asked.run}))
        outcome = compute(asked.data, request)
        write(outcome, asked.out)
    except (OSError, ValueError) as error:
        print(f"Бектест не виконано: {error}", file=sys.stderr)
        return 1
    print("\n".join(_short(outcome.result)))
    return 0
