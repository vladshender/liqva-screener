"""Variants that made the same trades: another name for one attempt, not one more of them."""

from collections.abc import Callable, Iterator, Mapping
import hashlib
import json
from pathlib import Path
from typing import Any

from liqva import hypothesis_history as history
from liqva.hypothesis_context import divisions, together

Variant = tuple[str, ...]
Period = tuple[str, ...]
Totals = tuple[Any, ...]
# Of a trade, before the spread and after it: how it ended and what it gave.
ENDED = ("end", "minute_us", "price", "points")


def totals(trades: dict[str, Any] | None) -> Totals | None:
    """The saved numbers that the same trades cannot differ in; None if there is no trade."""
    if not trades or not trades["trades"]:
        return None
    sides = (trades.get("gross"), trades.get("net"))
    return trades["trades"], *(side and side["mean_r"] for side in sides)


def _lines(directory: Path, name: str, told: dict[str, Any]) -> Iterator[dict[str, Any]]:
    """The evidence of every entry; the very lines the result names, or an error at the end."""
    checksum = hashlib.sha256()
    with history.year_events(directory, name) as lines:
        while line := lines.readline(history.LINE_LIMIT):
            checksum.update(line)
            yield json.loads(line)
    if checksum.hexdigest() != told["evidence_sha256"]:
        raise ValueError("hypothesis_artifact_corrupt")


def prints(root: Path, identifier: str, value: dict[str, Any]) -> tuple[str, ...]:
    """What tells the trades of a run, then those of each division by layers where they are met.

    In the order of `Attempt.of`. Random entries are left out: they belong to the comparison.
    """
    directory = root / history.artifact_dir(identifier)
    context = value.get("context")
    groups = [layers for layers, _ in divisions(context)] if context else []
    found: list[list[str]] = [[] for _ in range(1 + len(groups))]
    trades = _lines(directory, history.TRADES_FILE, value["trades"])
    if groups:
        assert context is not None
        entries = _lines(directory, history.CONTEXT_FILE, context)
        rows = zip(trades, entries, strict=True)
    else:
        rows = ((trade, {}) for trade in trades)  # type: ignore[assignment]
    for trade, entry in rows:
        if entry and entry["candidate"] != trade["candidate"]:
            raise ValueError("hypothesis_artifact_corrupt")
        if trade["reason"] is not None:
            continue
        sides = [trade[side] and [trade[side][key] for key in ENDED] for side in ("gross", "net")]
        told = json.dumps([trade["entry_us"], trade["stop"], trade["target"], *sides])
        found[0].append(told)
        if groups:
            states = [layer["state"] for layer in entry["layers"]]
            # Each layer alone, then both together: as the divisions go.
            met = [*states, *([together(states)] if len(groups) > len(states) else [])]
            for mine, state in zip(found[1:], met, strict=True):
                if state == "match":
                    mine.append(told)
    return tuple(hashlib.sha256("\n".join(sorted(rows)).encode()).hexdigest() for rows in found)


def twins(
    standing: Mapping[Variant, Mapping[Period, Totals | None]],
    same: Callable[[Variant, Variant, Period], bool],
) -> dict[Variant, Variant]:
    """Every variant under the name of the earliest one with the same trades.

    Two are the same if they share a period and on every one they share the trades agree. A group
    never has two that disagree. `standing` has variants of one setup, pair and side, oldest first;
    `same` reads the trades, and only where the saved numbers do not tell them apart already.
    """

    def agree(one: Variant, two: Variant) -> bool | None:
        shared = [period for period in standing[one] if period in standing[two]]
        if not shared:
            return None
        told = [(standing[one][period], standing[two][period]) for period in shared]
        return all(a is not None and a == b for a, b in told) and all(
            same(one, two, period) for period in shared
        )

    alike: dict[tuple[Period, Totals], list[Variant]] = {}
    groups: dict[Variant, list[Variant]] = {}
    for variant, periods in standing.items():
        near = dict.fromkeys(
            other
            for period, told in periods.items()
            if told is not None
            for other in alike.setdefault((period, told), [])
        )
        groups[variant] = [variant]
        for other in near:
            mine = groups[variant]
            theirs = groups[other]
            if mine is theirs or not agree(variant, other):
                continue
            if any(agree(a, b) is False for a in theirs for b in mine):
                continue
            theirs += mine
            for member in mine:
                groups[member] = theirs
        for period, told in periods.items():
            if told is not None:
                alike[period, told].append(variant)
    first: dict[int, Variant] = {}
    return {variant: first.setdefault(id(group), variant) for variant, group in groups.items()}
