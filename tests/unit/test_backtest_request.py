"""What may be asked of a backtest, and the numbers of closed trades counted by hand."""

from dataclasses import replace
from decimal import Decimal
from fractions import Fraction
import json

from pydantic import ValidationError
import pytest

from liqva.backtest_request import AccountChoice, BacktestRequest, DayChoice
from liqva.backtest_run import day_starts, fingerprint
from liqva.domain.backtest.engine import Rules
from liqva.domain.backtest.figures import EMPTY, Row, figures, told
from liqva.domain.backtest.money import Swap
from liqva.domain.backtest.ways import WAYS
from liqva.domain.plans.base import PlanParameter
from liqva.domain.trade import MINUTE
from liqva.domain.v2 import TimeRange
from liqva import fx_m1
from tests.unit.backtest_ways import ANY
from tests.unit.test_fx_m1 import us

RUN = "10000000-0000-4000-8000-000000000001"


def request(**values):
    return BacktestRequest.model_validate_json(json.dumps({"run_id": RUN, **values}))


def fault(**values):
    with pytest.raises(ValidationError) as found:
        request(**values)
    return [(error["loc"], error["msg"]) for error in found.value.errors()]


def test_every_usual_number_is_written_into_the_request():
    told_request = request().model_dump()
    assert told_request == {
        "run_id": RUN,
        "mode": "account",
        "way": {"id": "market-one-target-v1", "parameters": {}},
        "account": {
            "balance": "10000",
            "sizing": {"kind": "risk", "value": "1"},
            "lots": {"contract": 100_000, "step": "0.01", "least": "0.01", "most": "100"},
            "places": 1,
            "leverage": 100,
            "commission": "3.5",
            "slippage_pips": "0.3",
            "swap": None,
            "limit_through_points": 1,
            "close_buffer_minutes": 10,
            "day": {"zone": "America/New_York", "time": "17:00"},
        },
    }
    again = BacktestRequest.model_validate_json(json.dumps(told_request))
    assert again.model_dump() == told_request
    assert request(mode="research").account is None
    # The mechanism alone leaves before a closure as early as an account does.
    assert AccountChoice().rules(10).close_buffer_us == Rules().close_buffer_us == 10 * MINUTE


def test_one_number_has_one_text_and_one_fingerprint():
    same = [
        request(account={"commission": text, "balance": "10000.00", "sizing": {"value": "1.0"}})
        for text in ("3.5", "3.50", "3.500000")
    ]
    names = {fingerprint(value, "0" * 64) for value in (*same, request())}
    assert len(names) == 1
    others = [
        fingerprint(request(account={"commission": "3.51"}), "0" * 64),
        fingerprint(request(), "1" * 64),
        fingerprint(request(mode="research"), "0" * 64),
    ]
    assert len(names | set(others)) == 4
    swap = request(account={"swap": {"long": "-7.10", "short": "-0"}}).account.swap
    assert (swap.long, swap.short) == ("-7.1", "0")


def test_the_terms_of_an_account():
    choice = AccountChoice.model_validate_json(
        json.dumps(
            {
                "balance": "2500.5",
                "sizing": {"kind": "lot", "value": "0.2"},
                "places": 3,
                "leverage": 30,
                "commission": "2",
                "slippage_pips": "1.2",
                "swap": {"long": "-7.1", "short": "2"},
                "limit_through_points": 0,
                "close_buffer_minutes": 15,
            }
        )
    )
    terms, rules = choice.terms(), choice.rules(10)
    assert (terms.balance, terms.places, terms.leverage) == (Decimal("2500.5"), 3, 30)
    assert (terms.sizing.kind, terms.sizing.value) == ("lot", Decimal("0.2"))
    assert terms.costs.commission == 2
    assert terms.costs.swap == Swap(Decimal("-7.1"), Decimal(2))
    assert (rules.mode, rules.slippage, rules.through) == ("account", 12, 0)
    assert rules.close_buffer_us == 15 * MINUTE
    pair = choice.pair("USDJPY", 3, 10)
    assert (pair.symbol, pair.digits, pair.contract) == ("USDJPY", 3, 100_000)
    with pytest.raises(ValueError, match="backtest_slippage_between_points"):
        AccountChoice(slippage_pips="0.35").rules(10)


@pytest.mark.parametrize(
    "values, where, why",
    [
        ({"extra": 1}, ("extra",), "Extra inputs"),
        ({"account": {"spread": "1"}}, ("account", "spread"), "Extra inputs"),
        ({"run_id": "../x"}, ("run_id",), "match pattern"),
        ({"mode": "live"}, ("mode",), "'account' or 'research'"),
        ({"way": {"id": "other-v1"}}, ("way", "id"), "unknown_backtest_way"),
        ({"way": {"parameters": {"x": 1}}}, ("way", "parameters", "x"), "Extra inputs"),
        ({"mode": "research", "account": {}}, (), "research_has_no_account"),
        ({"account": {"balance": 10000.0}}, ("account", "balance"), "valid string"),
        ({"account": {"balance": "0"}}, ("account",), "backtest_balance_not_in_cents"),
        ({"account": {"balance": "1.001"}}, ("account",), "backtest_balance_not_in_cents"),
        ({"account": {"balance": "-5"}}, ("account", "balance"), "match pattern"),
        ({"account": {"commission": "1e3"}}, ("account", "commission"), "match pattern"),
        ({"account": {"commission": "-1"}}, ("account", "commission"), "match pattern"),
        ({"account": {"leverage": 0}}, ("account", "leverage"), "greater than"),
        ({"account": {"places": True}}, ("account", "places"), "valid integer"),
        ({"account": {"close_buffer_minutes": 0}}, ("account", "close_buffer_minutes"), "greater"),
        ({"account": {"sizing": {"value": "0"}}}, ("account", "sizing"), "backtest_sizing"),
        ({"account": {"sizing": {"value": "101"}}}, ("account", "sizing"), "backtest_sizing"),
        (
            {"account": {"sizing": {"kind": "lot", "value": "0.015"}}},
            ("account",),
            "backtest_lot_rules",
        ),
        (
            {"account": {"sizing": {"kind": "lot", "value": "101"}}},
            ("account",),
            "backtest_lot_rules",
        ),
        ({"account": {"lots": {"step": "0.03"}}}, ("account", "lots"), "backtest_lot_rules"),
        ({"account": {"lots": {"contract": 7}}}, ("account", "lots"), "backtest_lot_rules"),
        ({"account": {"swap": {"long": "1"}}}, ("account", "swap", "short"), "required"),
        ({"account": {"day": {"zone": "UTC"}}}, ("account", "day", "zone"), "Input should be"),
        ({"account": {"day": {"time": "24:00"}}}, ("account", "day", "time"), "match pattern"),
    ],
)
def test_wrong_requests_name_their_field(values, where, why):
    [(place, message)] = fault(**values)
    assert place == where and why in message


def test_the_numbers_of_a_way_are_checked_and_written(monkeypatch):
    far = PlanParameter("far", "Далі", "Пунктів", 5, 1, 9)
    monkeypatch.setitem(WAYS, ANY.id, replace(ANY, parameters=(far,)))
    assert request(way={"id": ANY.id}).way.model_dump()["parameters"] == {"far": 5}
    changed = request(way={"id": ANY.id, "parameters": {"far": 9}}).way
    assert changed.model_dump()["parameters"] == {"far": 9}
    for wrong in (0, 10, "5", 5.0):
        [(place, _)] = fault(way={"id": ANY.id, "parameters": {"far": wrong}})
        assert place == ("way", "parameters", "far")


def test_days_begin_where_the_account_says():
    # The clocks in New York go forward on Sunday, 9 March.
    span = TimeRange(us(2025, 3, 7), us(2025, 3, 11))
    ours = day_starts(DayChoice(), [span])
    assert ours[1:-1] == fx_m1.day_starts(span.start_us, span.end_us)[1:-1]
    assert ours == sorted(set(ours)) and ours[0] < span.start_us and ours[-1] > span.end_us
    athens = day_starts(DayChoice(zone="Europe/Athens", time="00:00"), [span])
    assert us(2025, 3, 7, 22) in athens and us(2025, 3, 8, 22) in athens
    # 02:30 does not exist on that day in New York: the day begins an hour later by the clock.
    skipped = day_starts(DayChoice(time="02:30"), [span])
    assert us(2025, 3, 8, 7, 30) in skipped and us(2025, 3, 9, 7, 30) in skipped
    assert us(2025, 3, 10, 6, 30) in skipped
    # Two periods with a year between them have no days in between.
    far = TimeRange(us(2026, 3, 2), us(2026, 3, 3))
    both = day_starts(DayChoice(), [span, far])
    assert both == sorted({*ours, *day_starts(DayChoice(), [far])})


def test_numbers_are_rounded_half_to_even_without_binary_fractions():
    assert [told(Fraction(n, 1000)) for n in (5, 15, 25, -5, -15, 1005)] == [
        "0.00",
        "0.02",
        "0.02",
        "0.00",
        "-0.02",
        "1.00",
    ]
    assert told(Decimal("-0.004")) == "0.00"
    assert (
        told(7) == "7.00" and told(Fraction(2, 3), 4) == "0.6667" and told(Fraction(5, 2), 0) == "2"
    )
    assert told(Fraction(-1, 3), 3) == "-0.333"


def test_figures_by_hand():
    when = [
        us(2024, 12, 30),
        us(2024, 12, 31, 23, 59),
        us(2025, 1, 1),
        us(2025, 1, 5),
        us(2025, 2, 1),
    ]
    nets = [Fraction(n) for n in ("100", "-50.5", "-49.5", "0", "-10")]
    rows = [Row(at, net, net / 50) for at, net in zip(when, nets)]
    value = figures(rows)
    assert {k: v for k, v in value.items() if k not in ("years", "months")} == {
        "trades": 5,
        "wins": 1,
        "losses": 3,
        "net": "-10.00",
        "r": "-0.2000",
        "wins_percent": "20.00",
        "profit_factor": "0.9091",  # 100 / 110.
        "average_net": "-2.00",
        "average_win": "100.00",
        "average_loss": "-36.67",
        "average_r": "-0.0400",
        "losing_streak": 2,  # A trade that brought nothing is not a loss.
        "empty": {},
    }
    assert value["years"] == [
        {"period": "2024", "trades": 2, "wins": 1, "losses": 1, "net": "49.50", "r": "0.9900"},
        {"period": "2025", "trades": 3, "wins": 0, "losses": 2, "net": "-59.50", "r": "-1.1900"},
    ]
    assert [(m["period"], m["net"]) for m in value["months"]] == [
        ("2024-12", "49.50"),
        ("2025-01", "-49.50"),
        ("2025-02", "-10.00"),
    ]


@pytest.mark.parametrize(
    "nets, empty",
    [
        (
            [],
            dict.fromkeys(
                (
                    "wins_percent",
                    "profit_factor",
                    "average_net",
                    "average_win",
                    "average_loss",
                    "average_r",
                ),
                "no_trades",
            ),
        ),
        ([5, 7], {"profit_factor": "no_losses", "average_loss": "no_losses"}),
        ([-5], {"average_win": "no_wins"}),
        (
            [0],
            {"profit_factor": "no_losses", "average_win": "no_wins", "average_loss": "no_losses"},
        ),
    ],
)
def test_what_cannot_be_counted_is_empty_and_says_why(nets, empty):
    value = figures([Row(us(2025, 1, 1), Fraction(net), Fraction(net)) for net in nets])
    assert value["empty"] == empty and set(empty.values()) <= set(EMPTY)
    assert all(value[key] is None for key in empty)
    if nets == [-5]:
        assert value["profit_factor"] == "0.0000"


def test_a_trade_with_a_risk_below_a_cent_has_no_r():
    value = figures([Row(0, Fraction(1), None), Row(0, Fraction(2), None)])
    assert value["average_r"] is None and value["empty"]["average_r"] == "no_risk"
