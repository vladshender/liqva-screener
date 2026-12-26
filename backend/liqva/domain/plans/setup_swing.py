"""The nearest Swing of the setup timeframe that no price has passed since."""

from collections.abc import Mapping
from typing import Literal

from liqva.domain.plans.base import NO_TARGET, Levels, Opening, Plan
from liqva.domain.setups.base import Uses
from liqva.domain.setups.long_life import (
    MAX_CALENDAR_WAIT,
    MAX_SETUP_WAIT,
    Candle,
    LongLife,
    strict_extreme,
)


def levels(opening: Opening, _: Mapping[str, int]) -> Levels | str:
    """From the newest Swing back: an older one that is still not passed is never nearer.

    A candle that is not loaded hides whatever is older: its prices could have passed it.
    """
    spec, sign = opening.spec, opening.sign
    assert isinstance(spec, LongLife)
    side: Literal["high", "low"] = "high" if sign > 0 else "low"
    size = spec.swing_left + spec.swing_right + 1
    age = MAX_CALENDAR_WAIT.get(spec.zone_tf_s, MAX_SETUP_WAIT)
    row: list[Candle] = []  # Quoted candles in a row, newest first.
    for candle in reversed(opening.past.candles(spec.zone_tf_s, age)):
        if candle.kind == "not_loaded":
            break
        if candle.kind != "quoted":
            if candle.kind not in spec.formation_skips:
                row.clear()
            continue
        row.append(candle)
        if len(row) < size:
            continue
        price = strict_extreme(row[: -size - 1 : -1], spec.swing_left, side)
        if price is None:
            continue
        target = opening.points(price)
        if sign * (target - opening.close) <= 0:
            continue
        passed = opening.past.farthest(row[-spec.swing_left - 1].end_us)
        if passed is None or sign * (passed - target) <= 0:
            return Levels(opening.stop, target)
    return NO_TARGET


PLAN = Plan(
    id="setup-swing-v1",
    name="Swing таймфрейму сетапу",
    short="ціль — Swing таймфрейму сетапу",
    choice="Swing таймфрейму сетапу",
    description=(
        "Ціль — найближчий Swing на таймфреймі сетапу, якого ціна ще не пройшла. Шукаємо серед "
        f"останніх {MAX_SETUP_WAIT} свічок сетапу, а для тижнів і місяців — серед "
        f"{MAX_CALENDAR_WAIT[604_800]} і {MAX_CALENDAR_WAIT[2_592_000]}. Стоп задає сетап. "
        "Перед закриттям ринку угоду закриваємо."
    ),
    target_long="найближча вершина на свічках сетапу, якої ціна ще не пробила.",
    target_short="найближче дно на свічках сетапу, якого ціна ще не пробила.",
    levels=levels,
    uses=Uses(setup_timeframe=True, swing=True),
    reasons={NO_TARGET: "Немає Swing таймфрейму сетапу, якого ціна ще не пройшла"},
)
