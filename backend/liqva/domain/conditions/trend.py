"""The larger timeframe has moved the way of the entry: two closes some candles apart."""

from liqva.domain.conditions.base import (
    CONTEXT_TIMEFRAMES,
    EARLIER,
    Condition,
    Verdict,
    View,
    missing,
)
from liqva.domain.setups.base import Parameter
from liqva.domain.setups.long_life import MAX_CALENDAR_WAIT, MAX_SETUP_WAIT
from liqva.domain.v2 import FX_MONTH, FX_WEEK


def state(view: View) -> Verdict:
    """Only quoted candles count; one that is not loaded among them could be any of the two."""
    last, left = None, view.bars
    for candle in reversed(view.candles):
        if candle.kind == "not_loaded":
            return missing(candle)
        if candle.prices is None:
            continue
        if last is None:
            last = candle
            continue
        left -= 1
        if left:
            continue
        assert last.prices is not None
        before, now = candle.prices.close, last.prices.close
        with_entry = now > before if view.direction == "long" else now < before
        return Verdict(
            "match" if with_entry else "other",
            "with_entry" if with_entry else "unchanged" if now == before else "against_entry",
            (candle, last),
        )
    return EARLIER


CONDITION = Condition(
    id="trend",
    name="Напрям руху",
    short="рух у бік входу",
    description=(
        "Останнє відоме закриття вище за закриття на відведену кількість придатних свічок "
        "раніше — для Long; нижче — для Short. Рівні закриття умову не виконують."
    ),
    bars=Parameter(
        "bars",
        "Порівняти із закриттям",
        MAX_SETUP_WAIT,
        "На скільки придатних свічок {layer} раніше закрилася свічка, з якою порівнюємо",
        unit="setup",
        maxima=MAX_CALENDAR_WAIT,
    ),
    usual={tf: {FX_WEEK: 12, FX_MONTH: 6}.get(tf, 20) for tf in CONTEXT_TIMEFRAMES},
    state=state,
)
