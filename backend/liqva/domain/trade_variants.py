"""Two saved runs on one market and period: whether the later one is better, and what it changed.

Both are told by the trades of their evidence. What was changed between them, a setup, a plan or
a number, is not known here. Trades that both have cannot decide alone: a change of a setup that
only refuses entries leaves them equal. So the main number compares all trades of each run.
"""

from collections import Counter, defaultdict, deque
from collections.abc import Mapping, Sequence
from dataclasses import dataclass, replace
from decimal import Decimal
from fractions import Fraction
from typing import Any

from liqva.domain.hypothesis_comparison import _text
from liqva.domain.trade_statistics import (
    DIGITS,
    CURRENT,
    NO_SPREAD,
    SIDES,
    InR,
    Row,
    Rules,
    TradeSample,
    _known,
    _mean,
    _pairs,
    _results,
    _Sum,
    needs_weeks,
    place,
)

# The moment of the decision and the stop level of the setup, whatever stop its plan has.
Key = tuple[int, Decimal]
Known = list[tuple[Row, int]]
VERDICTS = {
    "above_zero": "better",
    "below_zero": "worse",
    "includes_zero": "no_difference",
    "no_interval": "not_enough",
}


@dataclass(frozen=True)
class Variant:
    """The trades of one run."""

    sample: TradeSample
    keys: Sequence[Key]  # Of every trade, in the same order: that of the journal.
    measure: InR
    years: Mapping[int, TradeSample] | None = None  # None for one period.
    longest_s: int = 0  # How long a trade of the run may last by its own term.


def _average(values: Known) -> Fraction | None:
    return _mean((points, row.risk) for row, points in values)


def _r(value: Fraction | None) -> str | None:
    return _text(value, DIGITS)


def shared_rules(one: Rules, two: Rules) -> Rules:
    """Two runs of the same rules keep them; any other pair is compared by the current ones."""
    return one if one == two else CURRENT


def compare(was: Variant, became: Variant, identity: str) -> dict[str, Any]:
    """The numbers of the comparison; `identity` seeds the intervals and has no order in it."""
    rules = shared_rules(was.measure.rules, became.measure.rules)
    longest = max(was.longest_s, became.longest_s)
    measure = replace(
        became.measure,
        spread=was.measure.spread and became.measure.spread,
        # An earlier run with trades of exactly a day was counted by days.
        weeks=was.measure.weeks
        or became.measure.weeks
        or (rules == CURRENT and needs_weeks(longest)),
        rules=rules,
    )
    pick = SIDES[measure.spread]

    def known(sample: TradeSample) -> Known:
        return _known((row, pick(row)) for row in sample.rows)

    def apart(values: Sequence[Sequence[tuple[int, int, int]]], label: str) -> dict[str, Any]:
        first, second = values
        spans = [
            len({measure.span(bar_us) for bar_us, *_ in part}) if measure.spread else 0
            for part in values
        ]
        return {
            **measure.apart(second, first, identity, label),
            f"was_{measure.unit}": spans[0],
            f"became_{measure.unit}": spans[1],
        }

    both = was.sample, became.sample
    main = apart([_results((r, r.net) for r in part.rows) for part in both], "variant-mean")
    against = apart(
        [_pairs(_known((r, r.net) for r in part.rows)) for part in both],
        "variant-minus-random",
    )
    where = place(main["difference_ci_low_r"], main["difference_ci_high_r"])
    return {
        "after_spread": measure.spread,
        "reason": None if measure.spread else NO_SPREAD,
        "interval_unit": measure.unit,
        "verdict": VERDICTS[where] if measure.spread else None,
        "unchanged": _unchanged(was, became),
        "difference": main,
        "against_random": against,
        "sum_r": {name: _total(known(part)) for name, part in zip(("was", "became"), both)},
        "groups": _groups(was, became, SIDES.index(pick)),
        "years": None
        if was.years is None or became.years is None
        else _years(
            {year: known(part) for year, part in was.years.items()},
            {year: known(part) for year, part in became.years.items()},
        ),
    }


def _unchanged(was: Variant, became: Variant) -> bool:
    """Both runs have the same trades with the same results, also those with an unknown end.

    Equal means could not say it. Both runs have the same prices, so trades of one moment enter
    at one price, and an equal risk is an equal stop of the plan.
    """

    def told(variant: Variant) -> Counter[tuple[object, ...]]:
        return Counter(
            (key, row.risk, row.gross.end, row.gross.points, row.net.end, row.net.points)
            for key, row in zip(variant.keys, variant.sample.rows, strict=True)
        )

    return bool(was.sample.rows) and told(was) == told(became)


def _total(values: Known) -> str | None:
    total = _Sum()
    for row, points in values:
        total.add(points, row.risk)
    return _r(total.total()) if values else None


def _groups(was: Variant, became: Variant, side: int) -> dict[str, Any]:
    """Trades with a known result that both runs have, and those that only one of them has.

    Equal ones are matched one to one in the order of the journal, so each trade is in one group.
    """

    def keyed(variant: Variant) -> list[tuple[Key, tuple[Row, int]]]:
        rows = zip(variant.keys, variant.sample.rows, strict=True)
        return [(key, found) for key, row in rows for found in _known([(row, SIDES[side](row))])]

    waiting: dict[Key, deque[tuple[Row, int]]] = defaultdict(deque)
    for key, trade in keyed(was):
        waiting[key].append(trade)
    before: Known = []
    after: Known = []
    added: Known = []
    for key, trade in keyed(became):
        if waiting[key]:
            before.append(waiting[key].popleft())
            after.append(trade)
        else:
            added.append(trade)
    removed = [trade for trades in waiting.values() for trade in trades]
    return {
        "common": {
            "trades": len(after),
            "was_mean_r": _r(_average(before)),
            "became_mean_r": _r(_average(after)),
        },
        "removed": {"trades": len(removed), "mean_r": _r(_average(removed))},
        "added": {"trades": len(added), "mean_r": _r(_average(added))},
    }


def _years(was: Mapping[int, Known], became: Mapping[int, Known]) -> dict[str, Any]:
    rows, better, compared = [], 0, 0
    for year in was:
        first, second = _average(was[year]), _average(became[year])
        apart = None if first is None or second is None else second - first
        if apart is not None:
            compared += 1
            better += apart > 0
        rows.append(
            {
                "year": year,
                "was": {"known": len(was[year]), "mean_r": _r(first)},
                "became": {"known": len(became[year]), "mean_r": _r(second)},
                "difference_r": _r(apart),
            }
        )
    return {"rows": rows, "compared": compared, "better": better}
