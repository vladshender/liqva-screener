"""Every setup with every plan depends on exactly those settings it declares, by whole runs.

The form shows a setting only when one of the two declares it. A wrong word would hide a setting
that changes the trades, or offer one that changes nothing, so both sides are proved here for the
whole catalogue. A new setup or a new plan is in the list as soon as it is in its registry.
"""

from dataclasses import replace
from itertools import count

import pytest

from liqva import fx_study
from liqva.domain.plans import PLANS
from liqva.domain.setups import SETUPS
from liqva.domain.setups.base import Setup, Uses
from liqva.hypothesis_run import HypothesisRequest
from tests.integration.long_market import END, START, store, two_files
from tests.integration.short_years import pin
from tests.integration.test_long_life import lines
from tests.integration.test_session_runs import LONDON, declare
from tests.integration.trade_market import EURUSD, HOLD, offer, trades, with_spread

ENTRY = 300
PAIRS = [(setup, plan) for setup in SETUPS for plan in (*SETUPS[setup].plans, None)]
SWINGS = ((2, 2), (1, 4), (9, 9))
SIDES = ("long", "short")


class Market:
    """Runs on six weeks. What a setup declares is no part of a run, so each is made once."""

    def __init__(self, tmp):
        self.tmp, self.kept, self.runs = tmp, {}, count()
        self.root = store(tmp, *(with_spread(data) for data in two_files()))

    def shown(self, *args, **options):
        req = request(self.root, *args, **options)
        key = req.model_dump_json()
        if key not in self.kept:
            self.kept[key] = shown(self.root, self.tmp / str(next(self.runs)), req)
        return self.kept[key]


@pytest.fixture(scope="module")
def market(tmp_path_factory):
    with pytest.MonkeyPatch.context() as patch:
        # The first versions count the silence of a night as missing data.
        patch.setattr(fx_study, "MIN_COVERAGE", 50)
        yield Market(tmp_path_factory.mktemp("uses"))


def request(root, setup, plan, side, zone=3600, swing=SWINGS[0]):
    """Every number is named, so another timeframe never brings another usual one."""
    known = SETUPS[setup]
    numbers = {item.name: known.usual(item.name, 3600, ENTRY) for item in known.all_parameters}
    numbers |= {"swing_left": swing[0], "swing_right": swing[1]}
    if "wick_denominator" in numbers:
        numbers["wick_denominator"] = 50  # A small wick is enough: more entries.
    return HypothesisRequest.model_validate(
        {
            **pin(root, EURUSD),
            "start_us": str(START),
            "end_us": str(END),
            "direction": side,
            "zone_tf_s": zone,
            "observation_tf_s": ENTRY,
            "setup": setup,
            "parameters": numbers,
            **({} if plan is None else {"plan": {"id": plan}}),
            **({} if known.level_hours is None else {"level_hours": LONDON}),
        }
    )


def shown(root, directory, req):
    """The entries, the trades and their random entries, without the ids made of the rules."""
    detail, evidence = trades(root, directory, req)

    def plain(rows):
        return [
            {k: v for k, v in row.items() if k not in ("candidate", "merged_into")} for row in rows
        ]

    events = plain(lines(directory))
    if req.plan is None:  # The target is the setup's own, and it is all in the events.
        return events, detail["comparison"]
    entries = [event for event in events if event["state"] == "confirmed"]
    told = {k: v for k, v in detail["trades"].items() if k != "evidence_sha256"}
    return entries, plain(evidence), told


def check(market, setup, plan):
    """Fails unless both words of the pair are true on this market."""
    own, of_plan = SETUPS[setup].uses, None if plan is None else PLANS[plan].uses
    zones = [zone for zone, entry in SETUPS[setup].spec.pairs if entry == ENTRY and zone != 3600]
    timeframe = own.setup_timeframe or (of_plan is not None and of_plan.setup_timeframe)
    # Without a plan the target is a Swing.
    swing = own.swing or of_plan is None or of_plan.swing
    for field, options, declared in (("zone", zones, timeframe), ("swing", SWINGS[1:], swing)):
        changed = False
        for side in SIDES:
            if changed:
                break  # One difference is enough; the lack of it is looked for on both sides.
            usual = market.shown(setup, plan, side)
            assert len(usual[0]) > 5, "too few entries to prove anything"
            for option in options:
                changed = changed or market.shown(setup, plan, side, **{field: option}) != usual
                assert declared or not changed, f"{setup}, {plan}: {field} {option} is not declared"
        assert changed == declared, f"{setup}, {plan}: {field} changes nothing"


@pytest.mark.parametrize("setup, plan", PAIRS)
def test_a_pair_depends_on_what_it_declares_and_on_nothing_else(market, setup, plan):
    check(market, setup, plan)


def test_a_new_setup_and_a_new_plan_are_checked_the_same_way(market, monkeypatch):
    """Both are only here: one module and one line of a registry each."""
    offer(monkeypatch, HOLD)
    near = declare(monkeypatch)
    check(market, near, HOLD.id)


@pytest.mark.parametrize(
    "setup, plan, wrong, message",
    [
        ("session-sweep-reclaim-v1", "risk-multiple-v1", Uses(True, False), "changes nothing"),
        ("session-sweep-reclaim-v1", "risk-multiple-v1", Uses(False, True), "changes nothing"),
        (
            "fvg-retest-rejection-swing-v2",
            "risk-multiple-v1",
            Uses(False, False),
            "is not declared",
        ),
        ("swing-sweep-reclaim-v2", "risk-multiple-v1", Uses(True, False), "is not declared"),
    ],
)
def test_a_wrong_word_is_noticed(market, monkeypatch, setup, plan, wrong, message):
    monkeypatch.setitem(SETUPS, setup, replace(SETUPS[setup], uses=wrong))
    with pytest.raises(AssertionError, match=message):
        check(market, setup, plan)


def test_nothing_is_declared_by_silence():
    """There is no usual answer: whoever adds a setup has to give one."""
    ready = SETUPS["session-sweep-reclaim-v1"]
    with pytest.raises(TypeError, match="uses"):
        Setup(ready.spec, ready.name, ready.description, ready.steps, ready.parameters)
