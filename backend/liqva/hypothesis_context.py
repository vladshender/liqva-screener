"""Larger timeframes as the context of entries: what each layer saw when an entry was decided.

Nothing here changes a case. Every entry is asked what was known on the larger timeframe at its
decision, and the entries are divided by the answer. The conditions themselves are declared in
`liqva.domain.conditions`; this mechanism knows neither their names nor those of the setups.
"""

from collections.abc import Callable, Iterator, Sequence
from dataclasses import dataclass, field
from decimal import Decimal
import gzip
import hashlib
from pathlib import Path
from typing import Any, Literal, Protocol, get_args

from liqva.domain.conditions import CONDITIONS
from liqva.domain.conditions.base import EARLIER, State, Verdict, View
from liqva.domain.features import FX_STUDY_LAG_US
from liqva.domain.hypothesis_comparison import Sample, adds_up, contrast, describe
from liqva.domain.hypothesis_types import HypothesisResult, _wire
from liqva.domain.setups.long_life import Candle
from liqva.domain.v2 import TimeRange
from liqva.hypothesis_history import CONTEXT_FILE, CONTEXT_LIMIT
from liqva.hypothesis_life import Place, Reading
from liqva.study_worker import encoded

STATES: tuple[State, ...] = get_args(State)
Groups = dict[State, Sample]
Counts = dict[str, int]
CANDLES = ("usable", "silent", "gap", "not_loaded")


class Layer(Protocol):
    """One layer as a request names it."""

    @property
    def timeframe_s(self) -> int: ...
    @property
    def condition(self) -> str: ...
    @property
    def bars(self) -> int: ...


Read = Callable[[int, int], Reading]  # A timeframe and the first moment to read it from.


class _Seen:
    """The candles of one layer, given out in time order as they become known."""

    def __init__(self, layer: Layer, read: Read, place: Place, period: TimeRange) -> None:
        self.layer, self.read, self.place, self.period = layer, read, place, period
        self.condition = CONDITIONS[layer.condition]
        self.counts: Counts = {}
        # Usually enough even with some unusable candles; an answer may ask for more.
        self._load(layer.bars + layer.bars // 8 + 8)

    def _load(self, count: int) -> None:
        """Read from `count` trading candles before the period, but not long before any data."""
        tf, hours = self.layer.timeframe_s, self.place.hours
        # The release of the first candles may owe something to those before them: they are left.
        spare = FX_STUDY_LAG_US // (tf * 1_000_000) + 2
        first = hours.reach(self.period.start_us, count + spare, tf)
        if self.place.loaded:
            data = min(self.place.loaded[0].start_us, self.period.start_us)
            first = max(first, hours.reach(data, 1 + spare, tf))
        self.count, self.first = count, first
        reading = self.read(tf, first)
        rows = list(reading)
        edge = rows[0].end_us + FX_STUDY_LAG_US if rows else 0
        self.rows = [row for row in rows if row.end_us > edge]
        self.known: list[Candle] = []
        self.counts = {name: reading.counts[name] for name in CANDLES}

    def at(self, decision_us: int) -> Sequence[Candle]:
        """Decisions never go back, so what is known only grows."""
        place = len(self.known)
        while place < len(self.rows) and self.rows[place].available_at_us <= decision_us:
            self.known.append(self.rows[place])
            place += 1
        return self.known

    def answer(
        self, decision_us: int, price: Decimal, direction: Literal["long", "short"]
    ) -> Verdict:
        while True:
            verdict = self.condition.state(
                View(
                    self.at(decision_us),
                    price,
                    direction,
                    self.layer.timeframe_s,
                    self.layer.bars,
                    decision_us,
                    self.place.hours,
                )
            )
            if verdict is not EARLIER:
                return verdict
            before = self.first
            self._load(2 * self.count)
            if self.first >= before:
                return verdict


def _empty() -> Groups:
    return {state: Sample() for state in STATES}


def together(states: Sequence[State]) -> State:
    """Two layers as one: known only when both are."""
    if "unknown" in states:
        return "unknown"
    return "match" if all(state == "match" for state in states) else "other"


@dataclass
class Context:
    """The entries of a period, or of several, divided by every layer and by both together."""

    layers: Sequence[Layer]
    candles: list[Counts]
    alone: list[Groups]
    both: Groups | None
    # Of this period only: the samples of every entry and the lines of evidence.
    groups: dict[str, list[Sample]] = field(default_factory=dict)
    lines: list[bytes] = field(default_factory=list)

    @classmethod
    def empty(cls, layers: Sequence[Layer]) -> "Context":
        return cls(
            layers,
            [dict.fromkeys(CANDLES, 0) for _ in layers],
            [_empty() for _ in layers],
            _empty() if len(layers) > 1 else None,
        )

    def _parts(self) -> list[Groups]:
        return [*self.alone, *([] if self.both is None else [self.both])]

    def add(self, other: "Context") -> None:
        for mine, theirs in zip(self.candles, other.candles, strict=True):
            for name, count in theirs.items():
                mine[name] += count
        for groups, more in zip(self._parts(), other._parts(), strict=True):
            for state in STATES:
                groups[state].add(more[state])

    def check(self, whole: Sample) -> None:
        """Every entry is in one group of each division, so the groups must make up the whole."""
        if not all(adds_up(whole, list(groups.values())) for groups in self._parts()):
            raise ValueError("hypothesis_context_mismatch")

    def fields(self, identity: str) -> dict[str, Any]:
        """The numbers of the groups. The seed is that of the whole run, whatever the layers are,
        so a layer has the same interval alone and next to another one."""
        # One kind of interval after another: those of one kind share their random words.
        contrasts = [contrast(p["match"], p["other"], identity) for p in self._parts()]
        told = [
            {
                "groups": {state: describe(groups[state], identity) for state in STATES},
                "match_minus_other": difference,
            }
            for groups, difference in zip(self._parts(), contrasts, strict=True)
        ]
        return {
            "layers": [
                {
                    "timeframe_s": layer.timeframe_s,
                    "condition": layer.condition,
                    "bars": layer.bars,
                    "candles": candles,
                    **numbers,
                }
                for layer, candles, numbers in zip(self.layers, self.candles, told)
            ],
            **({} if self.both is None else {"both": told[-1]}),
        }


def _evidence(verdict: Verdict) -> dict[str, Any]:
    """The state of a layer and why: candles, when they became known, closes and levels."""
    return {
        "state": verdict.state,
        "reason": verdict.reason,
        "candles": [
            {
                "start_us": candle.start_us,
                "end_us": candle.end_us,
                "available_at_us": candle.available_at_us,
                "kind": candle.kind,
                "close": None if candle.prices is None else candle.prices.close,
            }
            for candle in verdict.candles
        ],
        **({"levels": dict(verdict.levels)} if verdict.levels else {}),
    }


def look(
    result: HypothesisResult,
    layers: Sequence[Layer],
    read: Read,
    place: Place,
    period: TimeRange,
) -> Context:
    """Ask every layer about every entry, in the order of decisions."""
    seen = [_Seen(layer, read, place, period) for layer in layers]
    context = Context.empty(layers)
    for entry in result.events:
        if entry.state != "tracking":
            continue
        prices = entry.inputs[0].prices
        assert prices is not None
        verdicts = [
            part.answer(entry.decision_us, prices.close, result.spec.direction) for part in seen
        ]
        states = [verdict.state for verdict in verdicts]
        samples = [groups[state] for groups, state in zip(context.alone, states, strict=True)]
        if context.both is not None:
            samples.append(context.both[together(states)])
        context.groups[entry.candidate] = samples
        line = {
            "candidate": entry.candidate,
            "decision_us": entry.decision_us,
            "price": prices.close,
            "layers": [_evidence(verdict) for verdict in verdicts],
        }
        context.lines.append(encoded(_wire(line)) + b"\n")
    context.candles = [part.counts for part in seen]
    return context


class Journal:
    """The evidence of every entry of a run in one compressed file, whatever its years are."""

    def __init__(self, directory: Path) -> None:
        self.path = directory / CONTEXT_FILE
        self.raw = self.path.open("xb")
        # Neither a name nor a time: the same evidence is the same bytes.
        self.out = gzip.GzipFile("", "wb", 6, self.raw, mtime=0)
        self.checksum, self.entries = hashlib.sha256(), 0

    def __enter__(self) -> "Journal":
        return self

    def __exit__(self, *_: object) -> None:
        self.out.close()
        self.raw.close()

    def write(self, lines: Sequence[bytes]) -> None:
        for line in lines:
            self.checksum.update(line)
            self.out.write(line)
            self.entries += 1
        if self.raw.tell() > CONTEXT_LIMIT:
            raise ValueError("hypothesis_artifact_limit")

    def fields(self) -> dict[str, Any]:
        return {"entries": self.entries, "evidence_sha256": self.checksum.hexdigest()}


Division = tuple[list[dict[str, Any]], dict[str, Any]]


def divisions(context: dict[str, Any]) -> Iterator[Division]:
    """Every division of a saved run with its layers and groups: each alone, then both."""
    for layer in context["layers"]:
        yield [layer], layer["groups"]
    if "both" in context:
        yield context["layers"], context["both"]["groups"]
