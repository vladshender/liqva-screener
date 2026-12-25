"""The report of a run with layers of context."""

import copy

from fastapi.testclient import TestClient
import pytest

from liqva.api import ORIGIN, create_app
from liqva.hypothesis_report import Prices, _context
from tests.integration.test_api import TOKEN, login
from tests.integration.test_hypothesis_report import section, tables
from tests.integration.test_topdown_saved import BASE

pytest_plugins = ["tests.integration.test_topdown_saved"]


def test_the_report_has_the_layers_and_the_same_numbers(layered_run):
    owner, _, run, value = layered_run
    with TestClient(create_app(owner, [], TOKEN), base_url=ORIGIN) as http:
        login(http)
        text = http.get(f"{BASE}/history/{run}/report").json()["data"]["markdown"]
    assert "- Старший таймфрейм як контекст: 1 день: рух у бік входу; 4 год: у зоні FVG" in text
    assert "## 5. Старший таймфрейм" in text and "## 11. Для відтворення" in text
    assert "На скільки придатних денних свічок раніше" in text
    assert "життя зони: 20. Скільки торгових свічок 4 год зона діє" in text
    body = section(text, "Старший таймфрейм")
    assert "{" not in body and "Випадкові входи підібрано за годиною, а не за старшим" in body
    (_, candles), *divided = tables(body)
    context = value["context"]
    assert [row[1:] for row in candles] == [
        [str(layer["candles"][k]) for k in ("usable", "silent", "gap", "not_loaded")]
        for layer in context["layers"]
    ]
    assert len(divided) == 3
    for (_, rows), part in zip(divided, [*context["layers"], context["both"]], strict=True):
        assert [row[0] for row in rows] == [
            "Усі входи",
            "Умову виконано",
            "Не виконано",
            "Невідомо",
        ]
        groups = [value["comparison"], *part["groups"].values()]
        for row, group in zip(rows, groups, strict=True):
            assert row[1:3] == [str(group["entries"]), str(group["compared"])]
            assert row[7] == str(group["days"])
            if group["compared"]:
                shown = float(row[5].replace("−", "-").replace(",", "."))
                assert abs(shown - float(group["difference_pp"])) <= 0.05 + 1e-9
            else:
                assert row[3:7] == ["—", "—", "—", "немає"]


@pytest.mark.parametrize(
    "low,high,said",
    [
        (None, None, "Замало днів для висновку"),
        ("-1.0", "2.0", "Різниці не видно"),
        ("0.000000000000", "2.0", "Різниці не видно"),
        ("0.000000000001", "2.0", "старший таймфрейм допомагає"),
        ("-2.0", "-0.1", "старший таймфрейм заважає"),
    ],
)
def test_the_report_says_one_conclusion_for_every_layer_and_every_year(
    layered_run, low, high, said
):
    value = copy.deepcopy(layered_run[-1])
    [first, second], both = value["context"]["layers"], value["context"]["both"]
    first["match_minus_other"] = {
        "difference_pp": "1.25",
        "difference_ci_low_pp": low,
        "difference_ci_high_pp": high,
        "difference_ci_reason": None if low else "insufficient_days",
    }
    second["condition"] = "gone"  # A condition this version no longer has keeps its numbers.
    value["years"] = [{"year": 2025, "context": {"layers": [first, second], "both": both}}]
    lines = "\n".join(_context(value, Prices(5)))
    assert lines.count(said) >= 1 and "в. п.: 1,3" in lines
    assert "### 4 год: `gone`" in lines and "умови `gone` немає в каталозі" in lines
    yearly = [rows for head, rows in tables(lines) if head[0] == "Рік"]
    assert len(yearly) == 3 and all(rows[0][0] == "2025" for rows in yearly)
    assert yearly[0][0][-2] == "1,3"
