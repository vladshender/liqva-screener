"""Synthetic markets with a spread, plans that only tests have, and trades of a run."""

from dataclasses import replace
from random import Random

from liqva import fx_m1
from liqva.domain.plans import PLANS
from liqva.domain.plans.base import Levels, Plan, PlanParameter
from liqva.domain.setups import SETUPS
from liqva.domain.setups.base import Uses
from liqva.domain.v2 import TimeRange
from liqva.hypothesis_history import TRADES_FILE
from liqva.hypothesis_run import compute
from liqva.hypothesis_years import compute_years
from tests.integration.long_market import FVG, SWEEP, export
from tests.integration.test_long_life import lines
from tests.unit.test_fx_m1 import MIN, us

EURUSD = fx_m1.Profile.mt5("EURUSD", "MetaQuotes-Demo")
USDJPY = fx_m1.Profile.mt5("USDJPY", "MetaQuotes-Demo")
READY = ("nearest-swing-v1", "risk-multiple-v1", "setup-swing-v1")
# The clocks go back in Europe on 27 October and in the USA on 3 November.
AUTUMN = TimeRange(us(2024, 10, 13, 21), us(2024, 11, 15, 22))
EASY = {"swing_left": 1, "swing_right": 1, "target_bars": 200}
RULES = {FVG: {**EASY, "wick_denominator": 50}, SWEEP: EASY}


def with_spread(data, seed=1, choices=(0, 1, 2, 3, 6, 12)):
    """The same file with a spread in every minute, in points."""
    rng = Random(seed)
    header, *rows = data.split(b"\r\n")
    told = [b"%s\t%d" % (row.rsplit(b"\t", 1)[0], rng.choice(choices)) for row in rows if row]
    return b"\r\n".join([header, *told]) + b"\r\n"


def yen(data):
    """The same numbers of points with three digits: 1.10345 becomes 110.345."""
    header, *rows = data.split(b"\r\n")
    told = []
    for row in rows:
        if row:
            cells = row.split(b"\t")
            points = (cell.replace(b".", b"") for cell in cells[2:6])
            told.append(
                b"\t".join([*cells[:2], *(p[:-3] + b"." + p[-3:] for p in points), *cells[6:]])
            )
    return b"\r\n".join([header, *told]) + b"\r\n"


def autumn():
    """Five weeks of a yen pair: short silence, long gaps by day and quiet hours at night."""
    rng, gone = Random(20261225), set()
    days = (AUTUMN.end_us - AUTUMN.start_us) // (1440 * MIN)
    for length, times in ((2, 90), (5, 30), (6, 12), (30, 5), (90, 2)):
        for _ in range(times):
            at = AUTUMN.start_us + rng.randrange(days) * 1440 * MIN + rng.randrange(1440) * MIN
            gone |= set(range(at, at + length * MIN, MIN))
    return with_spread(yen(export(AUTUMN, 7, gone)), 7)


def wide(opening, numbers):
    """A stop farther than that of the setup, and a target three risks away."""
    stop = opening.stop - opening.sign * numbers["more"]
    risk = opening.price - stop
    if abs(risk) > 400:
        return "too_wide"
    return Levels(stop, opening.price + 3 * risk)


HOLD = Plan(
    id="hold-test-v1",
    name="Тримати через вихідні",
    short="стоп далі на {more} п.",
    choice="Стоп далі на {more} п.",
    description="План лише для тестів.",
    target_long="вища ціна.",
    target_short="нижча ціна.",
    levels=wide,
    uses=Uses(setup_timeframe=False, swing=False),
    parameters=(PlanParameter("more", "Далі, пунктів", "Наскільки стоп далі", 60, 0, 500),),
    reasons={"too_wide": "Стоп надто далекий"},
    through_close=True,
)


def offer(monkeypatch, *plans):
    """Adds plans to the registry and to every setup, as a module of a plan would."""
    for plan in plans:
        monkeypatch.setitem(PLANS, plan.id, plan)
    for key, setup in SETUPS.items():
        if setup.plans:
            more = (*setup.plans, *(plan.id for plan in plans))
            monkeypatch.setitem(SETUPS, key, replace(setup, plans=more))


def trades(root, directory, req):
    directory.mkdir(parents=True)
    detail = (compute if req.years is None else compute_years)(root, req, directory)
    return detail, lines(directory, TRADES_FILE) if req.plan else []
