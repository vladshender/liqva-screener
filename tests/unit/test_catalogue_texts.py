"""The form composes no text about a setup or a plan: whatever it offers must bring its own.

A new module is checked as soon as it is in its registry.
"""

from dataclasses import astuple, replace
import re

import pytest

from liqva import hypothesis_run, hypothesis_trades
from liqva.domain.plans import PLANS
from liqva.domain.setups import SETUPS
from liqva.hypothesis_history import _trades_overview


def missing():
    """What the form would have nothing to say about, by the answer of `GET /setups`."""
    rows, plans, lost = hypothesis_run.catalogue(), hypothesis_trades.catalogue(), []
    assert any(row["plans"] for row in rows) and plans
    for row in rows:
        if row["plans"]:
            told = row["formation"] or {}
            names = ("name", "description", "entry_long", "entry_short", "stop")
            lost += [f"{row['id']}.{name}" for name in names if not told.get(name, "").strip()]
    for plan in plans:
        known = {item["name"] for item in plan["parameters"]}
        named = set(re.findall(r"\{(\w+)\}", plan["choice"]))
        # Every number of the target is seen in the list, and nothing else is asked for.
        if not plan["choice"].strip() or named != known:
            lost.append(f"{plan['id']}.choice")
        for place in ("target_long", "target_short"):
            if not plan[place].strip() or not set(re.findall(r"\{(\w+)\}", plan[place])) <= known:
                lost.append(f"{plan['id']}.{place}")
        for item in plan["parameters"]:
            values = item["maximum"] - item["minimum"] + 1
            if item["words"] and len(set(item["words"])) != values:
                lost.append(f"{plan['id']}.{item['name']}.words")
    return lost


def test_every_offered_setup_and_plan_has_its_texts():
    assert missing() == []


def test_a_new_module_without_its_texts_is_found(monkeypatch):
    setup = next(item for item in SETUPS.values() if item.plans)
    plan = next(item for item in PLANS.values() if item.parameters)
    silent = replace(setup.formation, entry_short=" ")
    monkeypatch.setitem(SETUPS, "new-v1", replace(setup, formation=silent))
    monkeypatch.setitem(SETUPS, "bare-v1", replace(setup, formation=None))
    monkeypatch.setitem(PLANS, "new-plan-v1", replace(plan, id="new-plan-v1", choice="Без числа"))
    few = replace(plan.parameters[0], words=("удвічі",))
    vague = replace(plan, target_short=" ", target_long="{size}", parameters=(few,))
    monkeypatch.setitem(PLANS, "vague-plan-v1", replace(vague, id="vague-plan-v1"))
    names = ("name", "description", "entry_long", "entry_short", "stop")
    assert missing() == [
        "new-v1.entry_short",
        *(f"bare-v1.{name}" for name in names),
        "new-plan-v1.choice",
        "vague-plan-v1.target_long",
        "vague-plan-v1.target_short",
        "vague-plan-v1.multiple.words",
    ]
    # Without a text there is no such object at all.
    with pytest.raises(TypeError):
        type(setup.formation)(*astuple(setup.formation)[:-1])


def test_the_history_repeats_the_saved_range():
    main = {"difference_r": "0.1", "difference_ci_low_r": None, "difference_ci_high_r": None}
    mean = {"mean_r": "-0.2", "mean_ci_low_r": "-0.4", "mean_ci_high_r": "0.000000000000"}
    side = {**mean, "against_random": main}
    told = _trades_overview({"trades": 7, "gross": {"mean_r": "0.3"}, "net": side})
    assert told == {"trades": 7, "after_spread": True, **mean, **main}
    unknown = {**mean, "mean_ci_low_r": None, "mean_ci_high_r": None}
    told = _trades_overview({"trades": 7, "gross": {"mean_r": "0.3"}, "net": {**side, **unknown}})
    assert (told["mean_r"], told["mean_ci_low_r"], told["mean_ci_high_r"]) == ("-0.2", None, None)
    # Data without a spread have a mean and no range.
    told = _trades_overview(
        {"trades": 7, "gross": {"mean_r": "0.3"}, "net": None, "net_reason": "no_spread"}
    )
    assert (told["mean_r"], told["after_spread"]) == ("0.3", False)
    assert told["mean_ci_low_r"] is told["mean_ci_high_r"] is None
