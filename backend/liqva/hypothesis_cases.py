"""The cases of a saved run one by one: every trade, every entry without one, every case before that.

Nothing is calculated anew and nothing is saved. The rows are read from the verified files of the
run and counted: they must be exactly the numbers of its result, otherwise there is no list. The
steps and the reasons are told by their ids, so this knows no setup, no plan and no year.
"""

from collections import Counter
from collections.abc import Callable, Iterable, Iterator, Sequence
from contextlib import AbstractContextManager
from dataclasses import dataclass, field
from datetime import datetime, timedelta, timezone
from decimal import Decimal
from fractions import Fraction
import json
from pathlib import Path
from threading import Lock
from typing import Any, Literal, NamedTuple

from liqva import hypothesis_history as history
from liqva.domain.hypothesis_comparison import _text
from liqva.domain.trade import ENDS
from liqva.domain.trade_statistics import DIGITS, _mean
from liqva.fx_calendar import zone_info
from liqva.hypothesis_trades import CONFIRMED
from liqva.ingest import contained_open
from liqva.services.hypothesis_jobs import HypothesisJobs
from liqva.storage import StorageError
from liqva.study_worker import encoded

PAGE = 50
EPOCH = datetime(1970, 1, 1, tzinfo=timezone.utc)
# The groups of a run in the order of the screen: a plan makes trades, without one a case only
# enters. Every case is in exactly one.
PLANNED = ("trade", "no_trade", "no_entry")
UNPLANNED = ("entered", "no_entry")
OPEN = "censored"  # The end of a case that the period did not see to its own end.
PIP_POINTS = 10  # Of a run without a plan; one with a plan has its own number.
Order = Literal["worst", "best"]  # Of trades by their result; without it by time.
Path_ = list[dict[str, Any]]  # The events of one case.


def _require(fact: bool) -> None:
    """No list is better than one whose numbers disagree with the result."""
    if not fact:
        raise StorageError("study_unavailable")


def year_of(time_us: int) -> int:
    """A moment at the very end of a year belongs to that year, as every decision does."""
    return (EPOCH + timedelta(microseconds=time_us - 1)).year


class Kind(NamedTuple):
    """What the filter knows of a case. Only one without an entry has the step it stopped at."""

    group: str
    step: str | None
    reason: str


@dataclass(frozen=True)
class Case:
    kind: Kind
    year: int
    time_us: int
    row: bytes  # As it is sent: the largest run has tens of thousands of them.
    r: Fraction | None = None  # Of the result that the list shows, not rounded.


@dataclass(frozen=True)
class Cases:
    groups: tuple[str, ...]
    after_spread: bool | None  # Which result the rows tell; None without a plan.
    server: str
    rows: list[Case]
    counts: list[dict[str, Any]]


@dataclass
class _Found:
    """One case of one period before it is told."""

    key: str
    path: Path_
    entry: int | None = None  # The place of the event that entered.
    line: dict[str, Any] | None = None  # How the entry was traded.
    layers: list[dict[str, Any]] | None = None

    @property
    def last(self) -> dict[str, Any]:
        return self.path[-1]


@dataclass
class _Period:
    told: dict[str, Any]  # What is saved about it.
    cases: dict[str, _Found] = field(default_factory=dict)


class _Reader:
    def __init__(self, root: Path, identifier: str, value: dict[str, Any]) -> None:
        self.root, self.value, self.request = root, value, value["request"]
        self.prefix = history.artifact_dir(identifier) + "/"
        self.planned = "plan" in self.request
        self.sign = 1 if self.request["direction"] == "long" else -1
        identity = json.loads(value["source"]["dataset"]["identity_json"])
        self.server, self.digits = identity["server"], int(identity["digits"])
        self.zone = zone_info(identity["server_profile"]["zone"])
        self.moments: dict[int, dict[str, str]] = {}
        trades = value.get("trades")
        self.pip = PIP_POINTS if trades is None else trades["pip_points"]
        # One kind of result for the whole list, the one that the screen leads with.
        self.after_spread = None if trades is None else trades["net"] is not None
        phases = value["summary"]["censored_phase"]  # Every step where a case may be waiting.
        self.waiting = frozenset(phases) - {"tracking"}

    # ---- the files

    def _lines(self, part: str) -> Iterator[dict[str, Any]]:
        """The evidence of every entry of a run, in the order of entries; nothing without it."""
        if part not in self.request:
            return
        file, _ = history.EVIDENCE[part]
        with history.year_events(self.root, self.prefix + file) as lines:
            for raw in lines:
                yield json.loads(raw)

    def periods(self) -> list[_Period]:
        parts = self.value.get("years", [self.value])
        trades, layers = self._lines("plan"), self._lines("context")
        entered = CONFIRMED if self.planned else ("tracking",)
        found = []
        for told in parts:
            name = "events.jsonl"
            opened: Callable[[Path, str], AbstractContextManager[Iterable[bytes]]]
            opened = contained_open
            if "years" in self.value:
                name, opened = history.year_file(told["year"]), history.year_events
            period, events = _Period(told), 0
            with opened(self.root, self.prefix + name) as lines:
                for raw in lines:
                    event = json.loads(raw)
                    events += 1
                    key = event["candidate"]
                    _require((event["previous"] is None) != (key in period.cases))
                    case = period.cases.setdefault(key, _Found(key, []))
                    if event["state"] in entered:
                        case.entry = len(case.path)
                        if self.planned:
                            case.line = self._of(event, trades)
                        if "context" in self.request:
                            case.layers = self._of(event, layers)["layers"]
                    case.path.append(event)
            _require(events == told["event_count"])
            found.append(period)
        _require(next(trades, None) is None and next(layers, None) is None)
        return found

    @staticmethod
    def _of(event: dict[str, Any], lines: Iterator[dict[str, Any]]) -> dict[str, Any]:
        line = next(lines, None)
        _require(line is not None)
        assert line is not None
        _require(all(line[name] == event[name] for name in ("candidate", "decision_us")))
        return line

    def once(self, periods: Sequence[_Period]) -> None:
        """Leave a case that waited into the next year to that year, as the result does.

        Years meet when no market is open between them, and the result tells how many cases
        crossed. Between other years nobody is handed over: the result has them in both.
        """
        crossed = []
        for before, after in zip(periods, periods[1:]):
            if after.told["year"] == before.told["year"] + 1:
                waiting = [k for k, c in before.cases.items() if c.last["state"] in self.waiting]
                crossed.append((before, waiting, after))
        handed = self.value.get("handed_over", 0)
        if not handed:
            return
        # Neighbours that did not meet share no case.
        met = [(b, w) for b, w, a in crossed if w and all(key in a.cases for key in w)]
        _require(sum(len(waiting) for _, waiting in met) == handed)
        for before, waiting in met:
            for key in waiting:
                del before.cases[key]

    # ---- one case

    def kind(self, case: _Found) -> Kind:
        last = case.last
        still = last["state"] in self.waiting or last["state"] == "tracking"
        reason = OPEN if still else last["state"]
        if case.entry is None:
            return Kind("no_entry", last["state"] if still else last["previous"], reason)
        if case.line is None:
            return Kind("entered", None, reason)
        if case.line["reason"] is not None:
            return Kind("no_trade", None, case.line["reason"])
        # A trade ends by its plan: what the setup did after the entry is not told.
        return Kind("trade", None, case.line["net" if self.after_spread else "gross"]["end"])

    def at(self, value: int | str) -> dict[str, str]:
        """A moment in UTC and as the clock of the server showed it."""
        moment = int(value)
        if moment not in self.moments:  # Cases share their candles.
            wall = (EPOCH + timedelta(microseconds=moment)).astimezone(self.zone)
            told = wall.replace(tzinfo=None).isoformat(timespec="seconds")
            self.moments[moment] = {"us": str(moment), "server": told}
        return self.moments[moment]

    def price(self, points: str | None) -> str | None:
        return None if points is None else format(Decimal(points).scaleb(-self.digits), "f")

    def pips(self, points: int | Fraction) -> str | None:
        return _text(Fraction(points) / self.pip, 4)

    def _entry(self, case: _Found) -> dict[str, Any] | None:
        if case.entry is None:
            return None
        event, line = case.path[case.entry], case.line
        if line is None:
            close, stop = event["inputs"][0]["prices"]["close"], event.get("stop")
            if stop is None:  # A zone names the level by its far edge.
                stop = case.path[0]["zone"]["lower" if self.sign > 0 else "upper"]
            risk = self.sign * (Decimal(close) - Decimal(stop))
            return {
                "at": self.at(event["decision_us"]),
                "price": close,
                "stop": stop,
                "target": event["target"]["price"],
                "stop_pips": self.pips(Fraction(risk.scaleb(self.digits))),
                "spread_pips": None,
            }
        price, stop = line.get("price"), line.get("stop")
        stopped = price is not None and stop is not None
        return {
            "at": self.at(line.get("entry_us", event["decision_us"])),
            "price": self.price(price),
            "stop": self.price(stop),
            "target": self.price(line.get("target")),
            "stop_pips": self.pips(self.risk(line)) if stopped else None,
            "spread_pips": self.pips(int(line["spread"])) if self._spread(line) else None,
        }

    def _spread(self, line: dict[str, Any]) -> bool:
        """A file without a spread says zero: that is not a spread of zero."""
        if "spread" not in line:
            return False
        return bool(self.after_spread) or int(line["spread"]) > 0 or line.get("net") is not None

    def _side(self, side: dict[str, Any] | None, risk: int) -> dict[str, Any] | None:
        if side is None:
            return None
        points = side["points"]
        return {
            "end": side["end"],
            "at": self.at(side["minute_us"]),
            "price": self.price(side["price"]),
            "r": None if points is None else _text(Fraction(int(points), risk), DIGITS),
            "doubtful": side["doubtful"],
        }

    def _trade(self, line: dict[str, Any] | None) -> dict[str, Any] | None:
        if line is None or line["reason"] is not None:
            return None
        risk = self.risk(line)
        return {
            "gross": self._side(line["gross"], risk),
            "net": self._side(line["net"], risk),
            "nights": int(line["nights"]),
        }

    def _r(self, line: dict[str, Any] | None) -> Fraction | None:
        if line is None or line["reason"] is not None:
            return None
        points = line["net" if self.after_spread else "gross"]["points"]
        return None if points is None else Fraction(int(points), self.risk(line))

    def risk(self, line: dict[str, Any]) -> int:
        return self.sign * (int(line["price"]) - int(line["stop"]))

    def _step(self, event: dict[str, Any]) -> dict[str, Any]:
        prices = event["inputs"][0]["prices"]
        return {
            "state": event["state"],
            "candle": self.at(event["event_time_us"]),
            "known": self.at(event["decision_us"]),
            "close": None if prices is None else prices["close"],
        }

    @staticmethod
    def _source(event: dict[str, Any]) -> dict[str, Any]:
        """The level or the zone of a case, from its first event."""
        level = event.get("level")
        return {
            "level": None if level is None else level["price"],
            "zone": event["zone"] and {edge: event["zone"][edge] for edge in ("lower", "upper")},
        }

    def _winner(self, key: str | None, periods: Sequence[_Period]) -> dict[str, Any] | None:
        """The level or zone that took a shared entry.

        A setup with a short life reads the days before a period but tells only the cases formed
        inside it, so such a winner may be in no journal. One with a long life tells every case
        that waited when the period began: there a lost winner is damage.
        """
        if key is None:
            return None
        found = next((p.cases[key] for p in periods if key in p.cases), None)
        _require(found is not None or "carried_in" not in self.value["summary"])
        if found is None:
            return {"listed": False, "level": None, "zone": None}
        return {"listed": True, **self._source(found.path[0])}

    def tell(self, case: _Found, periods: Sequence[_Period], repeated: bool) -> Case:
        kind, first, entry = self.kind(case), case.path[0], self._entry(case)
        # With a plan the case is told up to its signal, and then by its trade.
        path = case.path if case.line is None else case.path[: case.entry]
        shown = self.at(first["decision_us"]) if entry is None else entry["at"]
        window = first.get("window")
        row = {
            "candidate": case.key,
            "group": kind.group,
            "step": kind.step,
            "reason": kind.reason,
            "at": shown,
            **self._source(first),
            "pivot": None if first.get("level") is None else self.at(first["level"]["pivot_us"]),
            "window": window and {edge: self.at(window[f"{edge}_us"]) for edge in ("start", "end")},
            "entry": entry,
            "trade": self._trade(case.line),
            "steps": [self._step(event) for event in path],
            "layers": case.layers
            and [
                {"timeframe_s": asked["timeframe_s"], "condition": asked["condition"], "state": s}
                for asked, s in zip(
                    self.request["context"], (seen["state"] for seen in case.layers), strict=True
                )
            ],
            "merged_into": self._winner(case.last.get("merged_into"), periods),
            "repeated": repeated,
        }
        time_us = int(shown["us"])
        return Case(kind, year_of(time_us), time_us, encoded(row), self._r(case.line))

    # ---- the numbers of the result

    def check(self, periods: Sequence[_Period]) -> None:
        summary = self.value["summary"]
        states: Counter[str] = Counter()
        ends: Counter[str] = Counter()
        waits: Counter[str] = Counter()
        for period in periods:
            for case in period.cases.values():
                states.update(event["state"] for event in case.path)
                state = case.last["state"]
                if state == "tracking" or state in self.waiting:
                    waits[state] += 1
                else:
                    ends[state] += 1
        ends[OPEN] = states[OPEN] = waits.total()
        _require(sum(len(period.cases) for period in periods) == summary["candidates"])
        for name, counted in (
            ("reached_state", states),
            ("terminal", ends),
            ("censored_phase", waits),
        ):
            _require(+counted == +Counter(summary[name]))
        if self.planned:
            lines = [[c.line for c in p.cases.values() if c.line is not None] for p in periods]
            if "years" in self.value:
                for period, part in zip(periods, lines, strict=True):
                    self._agree(part, period.told["trades"])
            self._agree([line for part in lines for line in part], self.value["trades"])

    def _agree(self, lines: list[dict[str, Any]], told: dict[str, Any]) -> None:
        traded = [line for line in lines if line["reason"] is None]
        refused = Counter(line["reason"] for line in lines if line["reason"] is not None)
        _require(len(lines) == told["entries"] and len(traded) == told["trades"])
        _require(refused == +Counter(told["no_trade"]))
        for name in ("gross", "net"):
            side = told[name]
            if side is None:
                continue
            seen = [(line[name], self.risk(line)) for line in traded]
            ends = Counter(result["end"] for result, _ in seen)
            known = [(int(r["points"]), risk) for r, risk in seen if r["points"] is not None]
            _require({end: ends[end] for end in ENDS} == side["ends"])
            _require(sum(result["doubtful"] for result, _ in seen) == side["doubtful"])
            _require(len(known) == side["known"])
            _require(_text(_mean(known), DIGITS) == side["mean_r"])


def _place(groups: Sequence[str], kind: Kind) -> tuple[int, str, int, str]:
    """Of the filter: groups and endings as the result has them, the rest by id."""
    end = ENDS.index(kind.reason) if kind.group == "trade" else 0
    return groups.index(kind.group), kind.step or "", end, kind.reason


def read(root: Path, identifier: str, value: dict[str, Any]) -> Cases:
    """Every case of a verified run, in the order of time."""
    reader = _Reader(root, identifier, value)
    periods = reader.periods()
    reader.once(periods)
    reader.check(periods)
    met = Counter(key for period in periods for key in period.cases)
    rows = [
        reader.tell(case, periods, met[case.key] > 1)
        for period in periods
        for case in period.cases.values()
    ]
    rows.sort(key=lambda row: row.time_us)
    groups = PLANNED if reader.planned else UNPLANNED
    counted = Counter((row.kind, row.year) for row in rows)
    counts = [
        {**kind._asdict(), "year": year, "cases": counted[kind, year]}
        for kind, year in sorted(counted, key=lambda key: (_place(groups, key[0]), key[1]))
    ]
    return Cases(groups, reader.after_spread, reader.server, rows, counts)


class _Last:
    """The run read last, kept in memory: its next page needs no second reading."""

    def __init__(self) -> None:
        self.lock = Lock()
        self.key: tuple[object, ...] | None = None
        self.cases: Cases | None = None

    def get(self, root: Path, identifier: str, value: dict[str, Any]) -> Cases:
        # The files of a run never change; its result names the bytes of its journals.
        parts = value.get("years", [value])
        key = root, identifier, *(part["events_sha256"] for part in parts)
        with self.lock:
            if self.key != key or self.cases is None:
                self.key = self.cases = None
                self.cases, self.key = read(root, identifier, value), key
            return self.cases


_last = _Last()


def _by_result(rows: list[Case], order: Order) -> list[Case]:
    """Equal results keep the order of time; trades with an unknown end are always the last."""
    known = [(row.r, row) for row in rows if row.r is not None]
    sign = 1 if order == "worst" else -1
    known.sort(key=lambda found: sign * found[0])
    return [row for _, row in known] + [row for row in rows if row.r is None]


def page(
    jobs: HypothesisJobs,
    identifier: str,
    group: str | None = None,
    step: str | None = None,
    reason: str | None = None,
    year: int | None = None,
    cursor: str | None = None,
    limit: int = PAGE,
    order: Order | None = None,
) -> dict[str, Any]:
    value = jobs.read(identifier)
    try:
        cases = _last.get(jobs.store.root, identifier, value)
    except (ArithmeticError, EOFError, KeyError, OSError, TypeError, ValueError):
        raise StorageError("study_unavailable") from None
    group = cases.groups[0] if group is None else group
    kinds = [row for row in cases.counts if row["group"] == group]
    if (
        group not in cases.groups
        or (order is not None and group != "trade")
        or (step is not None and all(row["step"] != step for row in kinds))
        or (reason is not None and all(row["reason"] != reason for row in kinds))
        or (year is not None and all(row["year"] != year for row in cases.counts))
    ):
        raise StorageError("invalid_parameters")
    found = [
        row
        for row in cases.rows
        if row.kind.group == group
        and step in (None, row.kind.step)
        and reason in (None, row.kind.reason)
        and year in (None, row.year)
    ]
    if order is not None:
        found = _by_result(found, order)
    # A cursor belongs to one run, one filter and one order.
    binding = ":".join(str(part or "") for part in (identifier, group, step, reason, year))
    if order is not None:
        binding += f":{order}"
    offset = 0
    if cursor is not None:
        place = cursor.removeprefix(binding + ":")
        if (
            place == cursor
            or not (place.isascii() and place.isdigit() and len(place) < 8)
            or str(int(place)) != place
            or not 0 < int(place) < len(found)
        ):
            raise StorageError("invalid_cursor")
        offset = int(place)
    end = offset + limit
    return {
        "groups": list(cases.groups),
        "after_spread": cases.after_spread,
        "server": cases.server,
        "counts": cases.counts,
        "group": group,
        "total": len(found),
        "offset": offset,
        "rows": [json.loads(row.row) for row in found[offset:end]],
        "next_cursor": f"{binding}:{end}" if end < len(found) else None,
    }
