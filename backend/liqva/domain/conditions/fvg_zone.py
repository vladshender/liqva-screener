"""The entry price lies in a live FVG of a larger timeframe that points the same way."""

from collections.abc import Sequence
from decimal import Decimal
from functools import cache

from liqva.domain.conditions.base import (
    CONTEXT_TIMEFRAMES,
    EARLIER,
    Condition,
    Verdict,
    View,
    missing,
)
from liqva.domain.fvg import FvgZone
from liqva.domain.setups.base import Parameter
from liqva.domain.setups.fvg_retest import LongFvgSpec
from liqva.domain.setups.long_life import MAX_CALENDAR_WAIT, MAX_SETUP_WAIT, Candle, Kind


@cache
def _detector(direction: str, timeframe_s: int) -> LongFvgSpec:
    """The formation and its joins are those of the setup; its entry timeframe plays no part."""
    return LongFvgSpec(
        direction="long" if direction == "long" else "short",
        zone_tf_s=timeframe_s,
        observation_tf_s=60,
    )


def _formation(
    candles: Sequence[Candle], last: int, size: int, skips: frozenset[Kind]
) -> tuple[Candle, ...] | Verdict | None:
    """The quoted candles in a row that end at a place; None if anything breaks the row."""
    found = [candles[last]]
    while len(found) < size:
        last -= 1
        if last < 0:
            return EARLIER
        candle = candles[last]
        if candle.kind == "not_loaded":
            return missing(candle)
        if candle.kind == "quoted":
            found.append(candle)
        elif candle.kind not in skips:
            return None
    return tuple(reversed(found))


def state(view: View) -> Verdict:
    """From the newest formation back to the oldest that may still live.

    A zone lives to the end of its last trading candle, that moment included. A candle that is
    not loaded hides whatever is older: it could have closed beyond any of those zones.
    """
    spec = _detector(view.direction, view.timeframe_s)
    long, skips = view.direction == "long", spec.formation_skips
    # A formation that ended with this candle has the one of the decision as its last.
    oldest = view.hours.reach(view.decision_us, view.bars, view.timeframe_s)
    worst: Decimal | None = None  # The farthest close after the formation in question.
    aside: tuple[tuple[Candle, ...], FvgZone] | None = None
    for place in range(len(view.candles) - 1, -1, -1):
        candle = view.candles[place]
        if candle.end_us < oldest:
            break
        if candle.kind == "not_loaded":
            return missing(candle)
        if candle.prices is None:
            continue
        formed = _formation(view.candles, place, spec.shape[0], skips)
        if isinstance(formed, Verdict):
            return formed
        zone = spec.found(formed) if formed is not None else None
        if zone is not None and formed is not None:
            far = zone.lower if long else zone.upper
            if worst is None or not spec.broken(worst, far):
                if zone.lower <= view.price <= zone.upper:
                    return Verdict("match", "in_zone", formed, _levels(zone))
                aside = aside or (formed, zone)
        close = candle.prices.close
        worst = close if worst is None else (min if long else max)(worst, close)
    else:
        return EARLIER
    if aside is None:
        return Verdict("other", "no_zone", tuple(view.candles[-1:]))
    return Verdict("other", "outside_zone", aside[0], _levels(aside[1]))


def _levels(zone: FvgZone) -> dict[str, Decimal]:
    return {"lower": zone.lower, "upper": zone.upper}


CONDITION = Condition(
    id="fvg_zone",
    name="Ціна в зоні FVG",
    short="у зоні FVG",
    description=(
        "Ціна входу лежить у живій зоні FVG того самого напряму, межі включно. Зона живе "
        "відведену кількість торгових свічок, доки жодна свічка не закрилася за її дальньою межею."
    ),
    bars=Parameter(
        "bars",
        "Життя зони",
        MAX_SETUP_WAIT,
        "Скільки торгових свічок {layer} зона діє після появи",
        unit="setup",
        maxima=MAX_CALENDAR_WAIT,
    ),
    usual={
        tf: LongFvgSpec(zone_tf_s=tf, observation_tf_s=60).return_bars for tf in CONTEXT_TIMEFRAMES
    },
    state=state,
)
