"""Larger timeframes as the context of entries: what each layer saw when an entry was decided.

Nothing here changes a case. Every entry is asked what was known on the larger timeframe at its
decision, and the entries are divided by the answer, or only those with the condition met become
trades. The conditions themselves are declared in `liqva.domain.conditions`; this mechanism knows
neither their names nor those of the setups.
"""

from collections.abc import Callable, Container, Iterable, Iterator, Sequence
from dataclasses import dataclass, field
from decimal import Decimal
import gzip
import hashlib
from pathlib import Path
from typing import Any, Literal, Protocol, get_args

from liqva.domain.conditions import CONDITIONS
from liqva.domain.conditions.base import EARLIER, State, Verdict, View
from liqva.domain.entry_hours import EntryHours
from liqva.domain.hypothesis_comparison import Sample, adds_up, contrast, describe
from liqva.domain.hypothesis_types import HypothesisResult, _wire
from liqva.domain.v2 import TimeRange
from liqva.hypothesis_history import CONTEXT_FILE, CONTEXT_LIMIT
from liqva.hypothesis_life import Known, Place, Reading
from liqva.study_worker import encoded

STATES: tuple[State, ...] = get_args(State)
Groups = dict[State, Any]
Counts = dict[str, int]
CANDLES = ("usable", "silent", "gap", "not_loaded")
# Why a run does not trade an entry before its plan is asked, in the order of the reasons.
OUTSIDE_HOURS = {"outside_hours": "Поза годинами входу"}
CONDITION = {
    "condition_not_met": "Умову старшого таймфрейму не виконано",
    "condition_unknown": "Умова старшого таймфрейму невідома: замало даних",
}


class Layer(Protocol):
    """One layer as a request names it."""

    @property
    def timeframe_s(self) -> int: ...
    @property
    def condition(self) -> str: ...
    @property
    def bars(self) -> int: ...


class Measure(Protocol):
    """What is counted about the entries of a group: samples that are added, and their numbers."""

    def empty(self) -> Any: ...
    def group(self, value: Any, identity: str) -> dict[str, Any]: ...
    def contrast(self, match: Any, other: Any, identity: str) -> dict[str, Any]: ...
    def adds_up(self, whole: Any, parts: Sequence[Any]) -> bool: ...


class TargetShare:
    """The share of targets, by the rules of a setup without a plan."""

    empty = Sample
    group = staticmethod(describe)
    contrast = staticmethod(contrast)
    adds_up = staticmethod(adds_up)


SHARE = TargetShare()
Read = Callable[[int, int], Reading]  # A timeframe and the first moment to read it from.


def refusal(hours: EntryHours | None, decision_us: int, states: Iterable[State]) -> str | None:
    """Why an entry is not allowed, the first reason in order; None if it is.

    The only rule, for an entry of a setup and for a random candle. `states` are those of the
    required layers and are asked only when their answer still matters.
    """
    if hours is not None and not hours.allows(decision_us):
        return "outside_hours"
    unknown = False
    for state in states:
        if state == "other":
            return "condition_not_met"
        unknown = unknown or state == "unknown"
    return "condition_unknown" if unknown else None


class _Seen:
    """The candles of one layer and the question asked about them."""

    def __init__(self, layer: Layer, read: Read, place: Place, period: TimeRange) -> None:
        self.layer, self.hours = layer, place.hours
        self.condition = CONDITIONS[layer.condition]
        self.candles = Known(layer.timeframe_s, read, place, period)
        # Usually enough even with some unusable candles; an answer may ask for more.
        self.candles.load(layer.bars + layer.bars // 8 + 8)
        self.whole = False  # Whether everything loaded before the period is already read.

    @property
    def counts(self) -> Counts:
        return {name: self.candles.counts[name] for name in CANDLES}

    def answer(
        self, decision_us: int, price: Decimal, direction: Literal["long", "short"]
    ) -> Verdict:
        while True:
            verdict = self.condition.state(
                View(
                    self.candles.at(decision_us),
                    price,
                    direction,
                    self.layer.timeframe_s,
                    self.layer.bars,
                    decision_us,
                    self.hours,
                )
            )
            if verdict is not EARLIER or self.whole:
                return verdict
            before = self.candles.first
            self.candles.load(2 * self.candles.count)
            self.whole = self.candles.first >= before


def _empty(measure: Measure) -> Groups:
    return {state: measure.empty() for state in STATES}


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
    groups: dict[str, list[Any]] = field(default_factory=dict)
    lines: list[bytes] = field(default_factory=list)
    measure: Measure = SHARE
    # Whether an entry needs every layer; then there is nothing to divide.
    required: bool = False
    states: dict[str, list[State]] = field(default_factory=dict)
    seen: Sequence[_Seen] = ()

    @classmethod
    def empty(
        cls, layers: Sequence[Layer], measure: Measure = SHARE, required: bool = False
    ) -> "Context":
        return cls(
            layers,
            [dict.fromkeys(CANDLES, 0) for _ in layers],
            [] if required else [_empty(measure) for _ in layers],
            _empty(measure) if len(layers) > 1 and not required else None,
            measure=measure,
            required=required,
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

    def check(self, whole: Any) -> None:
        """Every entry is in one group of each division, so the groups must make up the whole."""
        if not all(self.measure.adds_up(whole, list(g.values())) for g in self._parts()):
            raise ValueError("hypothesis_context_mismatch")

    def fields(self, identity: str) -> dict[str, Any]:
        """The numbers of the groups. The seed is that of the whole run, whatever the layers are,
        so a layer has the same interval alone and next to another one."""
        # One kind of interval after another: those of one kind share their random words.
        measure = self.measure
        contrasts = [measure.contrast(p["match"], p["other"], identity) for p in self._parts()]
        told = [
            {
                "groups": {state: measure.group(groups[state], identity) for state in STATES},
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
                for layer, candles, numbers in zip(
                    self.layers, self.candles, told or [{} for _ in self.layers]
                )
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
    entered: Container[str] = ("tracking",),
    measure: Measure = SHARE,
    required: bool = False,
) -> Context:
    """Ask every layer about every entry, in the order of decisions."""
    seen = [_Seen(layer, read, place, period) for layer in layers]
    context = Context.empty(layers, measure, required)
    context.seen = seen
    for entry in result.events:
        if entry.state not in entered:
            continue
        prices = entry.inputs[0].prices
        assert prices is not None
        verdicts = [
            part.answer(entry.decision_us, prices.close, result.spec.direction) for part in seen
        ]
        states = [verdict.state for verdict in verdicts]
        context.states[entry.candidate] = states
        samples = []
        if not required:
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

    def __init__(
        self, directory: Path, name: str = CONTEXT_FILE, limit: int = CONTEXT_LIMIT
    ) -> None:
        self.path, self.limit = directory / name, limit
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
        if self.raw.tell() > self.limit:
            raise ValueError("hypothesis_artifact_limit")

    def fields(self) -> dict[str, Any]:
        return {"entries": self.entries, "evidence_sha256": self.checksum.hexdigest()}


Division = tuple[list[dict[str, Any]], dict[str, Any]]


def divisions(context: dict[str, Any]) -> Iterator[Division]:
    """Every division of a saved run with its layers and groups: each alone, then both.

    A run that requires its layers divides nothing.
    """
    for layer in context["layers"]:
        if "groups" in layer:
            yield [layer], layer["groups"]
    if "both" in context:
        yield context["layers"], context["both"]["groups"]
