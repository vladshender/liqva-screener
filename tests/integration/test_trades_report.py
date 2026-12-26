"""The report of a run with a plan: its rules, the same numbers and the two conclusions."""

import copy
from decimal import Decimal
import json
from pathlib import Path

from fastapi.testclient import TestClient
import pytest

from liqva.api import ORIGIN, create_app
from liqva.domain.trade import ENDS
from liqva.hypothesis_report_trades import LIMITS, Plan, in_pips, in_r, main, quarters, years
from tests.integration.test_api import TOKEN, login
from tests.integration.test_hypothesis_report import section, tables
from tests.integration.test_trades_saved import BASE

# The screen is tested on the same numbers.
R_VECTOR = Path("frontend/src/api/fixtures/hypothesis/r.json")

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
    assert "а також план угоди" in section(text, "Скільки вже перевіряли")


@pytest.mark.parametrize(
    "mean, chance, words",
    [
        (
            ("0.2", "0.1", "0.3"),
            ("0.3", "0.1", "0.4"),
            ("так, у середньому +0,20R", "так, на +0,30R"),
        ),
        # Better than by chance and still a loss.
        (("-0.1", "-0.2", "-0.05"), ("0.1", "0.01", "0.2"), ("ні, у середньому", "так, на +0,10R")),
        (("0.1", "-0.1", "0.3"), ("-0.1", "-0.2", "-0.01"), ("не видно", "ні, гірший")),
        (("0.1", "0.000000000000", "0.3"), ("0.1", "0", "0.2"), ("не видно", "не видно")),
        (("0.1", None, None), ("0.1", None, None), ("замало днів", "замало днів")),
    ],
)
def test_two_questions_have_their_own_answers(traded_run, mean, chance, words):
    *_, value = traded_run
    trades = copy.deepcopy(value["trades"])
    net = trades["net"]
    net["mean_r"], net["mean_ci_low_r"], net["mean_ci_high_r"] = mean
    names = ("difference_r", "difference_ci_low_r", "difference_ci_high_r")
    net["against_random"].update(zip(names, chance))
    first, second, *_ = main(trades, Plan(value["request"]["plan"]))
    assert "Чи прибутковий після спреду" in first and words[0] in first
    assert "Чи кращий за випадкові" in second and words[1] in second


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
