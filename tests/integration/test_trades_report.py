"""The report of a run with a plan: its rules, the same numbers and the two conclusions."""

import copy
from decimal import Decimal
import json
from pathlib import Path

from fastapi.testclient import TestClient
import pytest

from liqva.api import ORIGIN, create_app
from liqva.domain.trade import ENDS
from liqva.hypothesis_report_trades import (
    LIMITS,
    Plan,
    in_pips,
    in_r,
    luck,
    main,
    quarters,
    verdicts,
    years,
)
from tests.integration.test_api import TOKEN, login
from tests.integration.test_hypothesis_report import section, tables
from tests.integration.test_trades_saved import BASE

# The screen is tested on the same numbers.
R_VECTOR = Path("frontend/src/api/fixtures/hypothesis/r.json")
ANSWERS = json.loads(
    Path("frontend/src/api/fixtures/hypothesis/answers.json").read_text(encoding="utf-8")
)

ATTEMPTS = json.loads(
    Path("frontend/src/api/fixtures/hypothesis/attempts.json").read_text(encoding="utf-8")
)

pytest_plugins = ["tests.integration.test_trades_saved"]


def shown(cell):
    return Decimal(cell.removesuffix("R").replace("−", "-").replace(",", "."))


def near(cell, value):
    if value is None:
        assert cell == "—"
    else:
        assert abs(shown(cell) - Decimal(value)) <= Decimal("0.005")


def test_the_report_has_the_plan_and_the_same_numbers(traded_run):
    owner, _, run, value = traded_run
    with TestClient(create_app(owner, [], TOKEN), base_url=ORIGIN) as http:
        login(http)
        text = http.get(f"{BASE}/history/{run}/report").json()["data"]["markdown"]
    trades = value["trades"]
    gross, net = trades["gross"], trades["net"]
    assert "- План угоди: ціль 3R" in text and "{" not in section(text, "Правила")
    rules = section(text, "Правила")
    assert "версія `risk-multiple-v1`" in rules
    assert "| Ціль у ризиках, R | `multiple` | 3 |" in rules
    # Nothing speaks of the target that a setup without a plan has.
    for word in ("Ціль визначено", "Ціль — найближчий", "Частка цілі", "в. п."):
        assert word not in text
    body = section(text, "Головне")
    [(_, rows)] = tables(body)
    assert [row[0] for row in rows] == [
        "До витрат",
        "Після спреду",
        "Ще +0,5 піпса",
        "Ще +1 піпс",
        "Ще +1,5 піпса",
    ]
    assert all(row[3:] == [""] * 7 for row in rows[2:])
    for row, side in zip(rows, (gross, net)):
        assert row[1] == str(side["known"])
        for cell, key in ((2, "mean_r"), (3, "median_r"), (5, "mean_win_r"), (6, "mean_loss_r")):
            near(row[cell], side[key])
        near(row[7], side["worst_r"])
        near(row[8], side["without_best"]["mean_r"])
        near(row[9], side["unknown_as_loss_r"])
    for row, cost in zip(rows[2:], net["extra_costs"][1:], strict=True):
        near(row[2], cost["mean_r"])
    assert f"- Входів: {trades['entries']}, із них угод: {trades['trades']}" in body
    path = section(text, "Шлях випадків")
    (_, steps), (_, ended) = tables(path)
    assert [row[1] for row in steps[-2:]] == [str(trades["entries"]), str(trades["trades"])]
    assert [row[2] for row in ended] == [str(count) for count in map(gross["ends"].get, ENDS)]
    assert [row[4] for row in ended] == [str(count) for count in map(net["ends"].get, ENDS)]
    assert [row[6] for row in ended] == [
        str(count) for count in map(net["against_random"]["random_ends"].get, ENDS)
    ]
    [(_, sizes)] = tables(section(text, "За розміром стопа"))
    for row, before, after in zip(sizes, gross["quarters"], net["quarters"], strict=True):
        assert row[2] == str(before["trades"])
        near(row[3], before["mean_r"])
        near(row[4], after["mean_r"])
    layer = value["context"]["layers"][0]["groups"]
    _, (_, groups) = tables(section(text, "Старший таймфрейм"))
    for row, group in zip(groups[1:], layer.values(), strict=True):
        assert row[1:3] == [str(group["entries"]), str(group["trades"])]
        near(row[4], group["net"]["against_random"]["difference_r"])
    for limit in LIMITS:
        assert f"- {limit}" in section(text, "Обмеження")
    tried = section(text, "Скільки вже перевіряли")
    assert "а також план угоди" in tried and ATTEMPTS["interval"] in tried
    assert ATTEMPTS["added"][0] in tried


def like(trades, case):
    """The result of an example: only what the answers are made of is changed."""
    trades = copy.deepcopy(trades)
    if (refused := case.get("no_trade")) is not None:
        return trades | {"trades": 0, "entries": sum(refused.values()), "no_trade": refused}
    if (years := case.get("no_spread")) is not None:
        return trades | {"net": None, "years_without_spread": years}
    net = trades["net"]
    if case.get("known") == 0:
        net["known"] = 0
        return trades
    trades["interval_unit"] = unit = case["unit"]
    net["mean_ci_low_r"], net["mean_r"], net["mean_ci_high_r"] = case["mean"]
    # Without a reserve it is an example of a run of the first rules.
    del net["reserve"]
    if "reserve" in case:
        net["reserve"] = {"pips": "0.5", "mean_ci_low_r": case["reserve"]}
    names = ("difference_ci_low_r", "difference_r", "difference_ci_high_r")
    against = net["against_random"]
    against.update(zip(names, case["chance"], strict=True))
    against["pairs"] = case.get("pairs", against["pairs"])
    net[unit], against[unit] = case["units"]
    return trades


@pytest.mark.parametrize("case", ANSWERS, ids=[case["name"] for case in ANSWERS])
def test_the_answers_are_those_of_the_screen(traded_run, case):
    *_, value = traded_run
    trades, told = like(value["trades"], case), case["told"]
    found = verdicts(trades)
    lines = main(trades, Plan(value["request"]["plan"]))
    if isinstance(told, str):
        assert found == told and lines[0] == f"- **{told}**"
        assert sum(told in line for line in lines) == 1
    else:
        assert [list(row) for row in found] == told
        assert lines[:2] == [f"- **{asked} {answer}.** {why}" for asked, answer, why in told]


def test_a_yes_is_explained_by_luck_as_on_the_screen(traded_run):
    *_, value = traded_run
    yes = next(case for case in ANSWERS if any(row[1].startswith("Так") for row in case["told"]))
    trades, plan = like(value["trades"], yes), Plan(value["request"]["plan"])
    for checks, said in ATTEMPTS["luck"]:
        assert luck(verdicts(trades), checks) == said
        assert main(trades, plan, None, checks)[2] == f"- {said}"
    for case in ANSWERS:
        if isinstance(case["told"], str) or not any(
            row[1].startswith("Так") for row in case["told"]
        ):
            assert luck(verdicts(like(value["trades"], case)), 21) is None


def test_a_reserve_needs_a_range_of_the_mean(traded_run):
    *_, value = traded_run
    plan = Plan(value["request"]["plan"])
    for low, high, told in (("0.1", "0.3", 1), (None, None, 0)):
        trades = copy.deepcopy(value["trades"])
        trades["net"] |= {"mean_ci_low_r": low, "mean_ci_high_r": high, "break_even_pips": "0.7"}
        lines = main(trades, plan)
        assert sum("далі середній результат стає нульовим" in line for line in lines) == told


def test_missing_numbers_are_told_in_words(traded_run):
    *_, value = traded_run
    plan = Plan(value["request"]["plan"])
    trades = copy.deepcopy(value["trades"])
    trades |= {"net": None, "net_reason": "no_spread", "years_without_spread": [2021, 2022]}
    first, *rest = main(trades, plan)
    assert "немає спреду за роки: 2021, 2022" in first
    assert not any("Після спреду" in line for line in rest)
    assert "Середній R після спреду" not in "".join(quarters(trades))
    yearly = {"trades": trades, "years": [{"year": 2021, "trades": trades}]}
    assert "немає спреду" in "".join(years(yearly))
    trades |= {"trades": 0}
    assert main(trades, plan)[0] == "- **Угод немає, тому результату немає.**"
    # A plan that has left the catalogue keeps its number and its parameters.
    gone = Plan({"id": "old-plan-v1", "parameters": {"size": 3}})
    assert gone.short == "`old-plan-v1`" and "| `size` | 3 |" in gone.rules()
    assert gone.reason("too_wide") == "`too_wide`"


def test_numbers_are_rounded_as_on_the_screen():
    for value, shown in json.loads(R_VECTOR.read_text(encoding="utf-8")):
        assert in_r(value) == shown
    assert in_r(None) == "—"
    assert [in_pips(v) for v in ("2.1500", "0.5000", "12.0000", "-0.751", None)] == [
        "2,15",
        "0,5",
        "12",
        "−0,75",
        "—",
    ]
