"""One account in numbers worked out by hand: lots, margin, the book, drawdown and its end."""

from decimal import Decimal as D
from types import SimpleNamespace

import pytest

from liqva.domain.backtest.account import Account, Terms
from liqva.domain.backtest.engine import Engine, Evening, Rules
from liqva.domain.backtest.money import Costs, Lots, Pair, Sizing, Swap
from liqva.domain.backtest.ways import WAYS
from liqva.domain.trade import MINUTE as M
from tests.unit.backtest_market import flat, market, signal
from tests.unit.backtest_ways import ANY

BOTH = pytest.mark.parametrize("long", [True, False])
EURUSD, USDJPY = Pair("EURUSD", 5, 10), Pair("USDJPY", 3, 10)
P = 110_000
TOP = 2 * P  # A short trade gets the same picture upside down around the same price.
ONE = WAYS["market-one-target-v1"]


def run(
    pieces,
    signals,
    *,
    long=True,
    pair=EURUSD,
    balance="10000.00",
    size=("risk", "1"),
    commission="3.5",
    swap=None,
    slippage=0,
    way=ONE,
    numbers=None,
    evenings=(),
    days=(),
    mode="account",
    places=1,
    leverage=100,
    **options,
):
    """`pieces` are bars, or several of them for years that do not follow one another."""
    pieces = pieces if isinstance(pieces, list) else [pieces]
    costs = Costs(D(commission), swap)
    terms = Terms(D(balance), Sizing(size[0], D(size[1])), costs, places, leverage)
    account = Account(pair, terms, long, 0, days)
    engine = Engine(Rules(mode, slippage), account, way, numbers or {}, evenings)
    for number, bars in enumerate(pieces, 1):
        end = max(bars) + 1
        inside = [s for s in signals if min(bars) * M <= s.decision_us < end * M]
        minutes = market(bars, long=long, end=end, top=TOP, **options)
        engine.run(minutes, inside, number == len(pieces))
    assert account.book.balance == D(balance) + sum(row.amount for row in account.book.rows)
    for number, money in account.money.items():
        assert money.net == sum(row.amount for row in account.book.rows if row.trade == number)
    return SimpleNamespace(
        account=account,
        engine=engine,
        balance=account.book.balance,
        rows=[(r.kind, str(r.lots), str(r.amount)) for r in account.book.rows],
        skipped=[(s.id, reason) for s, reason in engine.skipped],
    )


def at(name="a", decision=0, stop=P - 200, target=P + 400, *, long=True):
    return signal(name, decision, stop, target, long=long, top=TOP)


@BOTH
def test_a_trade_that_won(long):
    """Risk 202 points with the spread and 7 USD a lot: 100 / 209 = 0.478."""
    bars = flat(0, 60, P, 2) | {3: (P, P + 400, P - 5, P, 2)}
    found = run(bars, [at(long=long)], long=long, slippage=3)
    assert found.rows == [
        ("entry", "0.47", "0.00"),
        ("commission", "0.47", "-1.64"),  # 1.645 goes to the even cent.
        ("exit", "0.47", "185.65"),  # 395 points: 400 without the spread and the slippage.
        ("commission", "0.47", "-1.64"),
    ]
    assert found.balance == D("10182.37")
    (money,) = found.account.money.values()
    assert money.risk == D("98.22")  # 202 * 0.47 + 3.28
    assert (money.commission, money.swap) == (D("3.28"), 0)
    assert (money.spread, money.slippage) == (D("0.94"), D("1.41"))


@BOTH
def test_a_trade_that_lost(long):
    bars = flat(0, 60, P, 2) | {3: (P, P, P - 200, P, 2)}
    exact = run(bars, [at(long=long)], long=long)
    (money,) = exact.account.money.values()
    assert money.net == -money.risk == D("-98.22")
    slipped = run(bars, [at(long=long)], long=long, slippage=3)
    assert slipped.balance == D("9898.96")  # 208 points and the commission.


@BOTH
def test_a_yen_pair_is_converted_by_the_prices_of_the_exit(long):
    """150.000 and a stop 200 points away. The spread makes Bid and Ask differ at every moment."""
    price, top = 150_000, 300_000

    def yen(minute):
        bars = flat(0, 60, price, 10) | {3: minute}
        costs = Costs(D("3.5"))
        terms = Terms(D("10000.00"), Sizing("lot", D(1)), costs)
        account = Account(USDJPY, terms, long, 0)
        engine = Engine(Rules(), account, ONE, {})
        value = signal("a", 0, price - 200, price + 400, long=long, top=top)
        engine.run(market(bars, long=long, top=top), [value])
        return account.money[1]

    won, lost = (
        yen((price, price + 400, price, price, 10)),
        yen((price, price, price - 200, price, 10)),
    )
    # 390 points of a lot are 39 000 yen; they buy USD by the Ask of the exit.
    ask, bid = (150_410, 149_800) if long else (149_600, 150_190)
    assert won.net == round(D(39_000_000) / ask, 2) - 7
    # A loss of 210 points sells USD by the Bid of the exit.
    assert lost.net == -round(D(21_000_000) / bid, 2) - 7
    assert lost.net == -lost.risk


@BOTH
def test_the_balance_of_the_moment_gives_the_size(long):
    """The second trade risks one percent of what the first one has left."""
    bars = flat(0, 90, P) | {3: (P, P, P - 200, P, 0)}
    found = run(bars, [at("a", 0, long=long), at("b", 5, long=long)], long=long)
    # 100 / 207 = 0.483; the balance is then 9900.64 and 99.0064 / 207 = 0.478.
    assert [row[:2] for row in found.rows if row[0] == "entry"] == [
        ("entry", "0.48"),
        ("entry", "0.47"),
    ]


@BOTH
def test_other_sizes(long):
    bars = flat(0, 60, P)
    for size, lots in ((("lot", "0.3"), "0.30"), (("sum", "50"), "0.24"), (("risk", "2"), "0.96")):
        assert run(bars, [at(long=long)], long=long, size=size).rows[0][1] == lots


@BOTH
def test_a_position_that_cannot_be_opened(long):
    bars = flat(0, 60, P)
    small = run(bars, [at(long=long)], long=long, balance="100.00")
    assert small.skipped == [("a", "lot_too_small")]
    # A stop of 5 points: 100 / 12 = 8.33 lots hold 9163 USD; of 3 points: 10 lots hold 11 000.
    near = [at(stop=P - 5, long=long)]
    assert run(bars, near, long=long).rows[0][:2] == ("entry", "8.33")
    nearer = run(bars, [at(stop=P - 3, long=long)], long=long)
    assert (nearer.skipped, nearer.rows) == ([("a", "margin")], [])
    assert run(bars, near, long=long, leverage=50).skipped == [("a", "margin")]
    assert run(bars, near, long=long, leverage=None).rows[0][:2] == ("entry", "8.33")


@BOTH
def test_a_second_trade_needs_money_that_is_still_free(long):
    """Two places: the first trade holds 5500 USD and floats at a loss when the second one comes."""
    bars = flat(0, 5, P) | flat(5, 60, P - 100)
    signals = [at("a", 0, long=long), at("b", 6, long=long)]
    options = {"long": long, "size": ("lot", "5"), "places": 2}
    # 5500, 500 and 17.50 for the first; 17.50 and 5495 for the second, bought at 109 900. A short
    # one is sold at 110 100 and holds 5505.
    enough = D("11530.00") if long else D("11540.00")
    assert run(bars, signals, balance=enough, **options).skipped == []
    assert run(bars, signals, balance=enough - D("0.01"), **options).skipped == [("b", "margin")]


@BOTH
def test_parts_pay_their_own_commission(long):
    bars = flat(0, 60, P) | {3: (P, P + 250, P, P, 0), 5: (P, P + 400, P, P, 0)}
    numbers = {"first_percent": 50, "first_tenths": 10}
    found = run(bars, [at(long=long)], long=long, way=ANY, numbers=numbers, size=("lot", "0.05"))
    assert found.rows == [
        ("entry", "0.05", "0.00"),
        ("commission", "0.05", "-0.18"),  # 0.175
        ("partial", "0.02", "4.00"),
        ("commission", "0.02", "-0.07"),
        ("exit", "0.03", "12.00"),
        ("commission", "0.03", "-0.10"),  # 0.105
    ]


@BOTH
@pytest.mark.parametrize("pair", [EURUSD, USDJPY])
@pytest.mark.parametrize("lots", ["0.01", "0.37", "5"])
def test_breakeven_returns_the_spread_and_the_commission(long, pair, lots):
    """Leaving there brings nothing; a point worse would be a loss."""
    spread = 7
    bars = flat(0, 5, P, spread) | {3: (P, P + 300, P, P + 250, spread)}
    bars |= (
        flat(4, 6, P + 250, spread) | {6: (P + 100, P + 100, P - 50, P, spread)} | flat(7, 60, P)
    )
    found = run(
        bars,
        [at(long=long)],
        long=long,
        pair=pair,
        way=ANY,
        numbers={"even_tenths": 10},
        size=("lot", lots),
        leverage=None,
        slippage=2,
    )
    (trade,) = found.engine.trades
    (done,) = trade.exits
    assert (done.kind, done.place) == ("stop", 6)
    account = found.account
    fees = 2 * account.terms.costs.fee(D(lots))
    sides = account._sides(done.quote, spread)
    assert pair.usd(done.quote - trade.price, D(lots), *sides) - fees >= 0
    sides = account._sides(done.quote - 1, spread)
    assert pair.usd(done.quote - 1 - trade.price, D(lots), *sides) - fees < 0
    # Only the slippage of the stop itself is lost.
    assert -D("0.03") * D(lots) * 100 <= account.money[1].net <= D("0.02") * D(lots) * 100


# Swap.


@BOTH
def test_a_swap_is_a_line_of_the_book(long):
    evenings = [Evening(2 * M, 1), Evening(5 * M, 3), Evening(7 * M, 0)]
    options = {"long": long, "evenings": evenings, "size": ("lot", "1")}
    found = run(flat(0, 60, P), [at(long=long)], swap=Swap(D("-7.2"), D("-7.2")), **options)
    swaps = [row for row in found.account.book.rows if row.kind == "swap"]
    assert [(row.time_us, str(row.amount)) for row in swaps] == [
        (2 * M, "-7.20"),
        (5 * M, "-21.60"),
    ]
    assert found.account.money[1].swap == D("-28.80")
    # Received by the one side and paid by the other.
    found = run(flat(0, 60, P), [at(long=long)], swap=Swap(D(-5), D(2)), **options)
    assert found.account.money[1].swap == (D(-20) if long else D(8))
    unknown = run(flat(0, 60, P), [at(long=long)], **options)
    assert unknown.account.money[1].swap == 0
    assert (unknown.engine.trades[0].nights, unknown.engine.trades[0].swap_nights) == (3, 4)


# What the account was worth.


@BOTH
def test_drawdown_by_balance_and_by_value(long):
    """A lot is a dollar a point, and there is no commission."""
    bars = flat(0, 60, P) | {
        3: (P, P + 300, P - 100, P + 200, 0),
        4: (P + 200, P + 200, P - 150, P, 0),
        5: (P, P, P - 200, P, 0),
    }
    found = run(bars, [at(long=long)], long=long, size=("lot", "1"), commission="0").account
    balance, value = found.by_balance.money, found.by_value.money
    assert (balance.peak, balance.low, balance.low_us) == (10_000, 9_800, 5 * M)
    # The peak was inside minute 3; the stop at minute 5 is the lowest value.
    assert (value.peak, value.peak_us, value.low, value.low_us) == (10_300, 3 * M, 9_800, 5 * M)
    assert value == found.by_value.percent


@BOTH
def test_the_worst_order_inside_a_minute_is_assumed(long):
    """High first, then low; the profit of a target comes after the low of its minute."""
    calm = flat(0, 60, P)
    one = {"long": long, "size": ("lot", "1"), "commission": "0"}
    found = run(calm | {3: (P, P + 300, P - 150, P, 0)}, [at(long=long)], **one).account
    assert found.by_value.money.drop == 450
    found = run(calm | {3: (P, P + 400, P - 150, P, 0)}, [at(long=long)], **one).account
    assert (found.by_value.money.peak, found.by_value.money.low) == (10_400, 9_850)
    assert found.by_balance.money.drop == 0
    # After a stop nothing of the same minute matters, and a target caps the peak before it.
    found = run(calm | {3: (P, P + 900, P - 900, P, 0)}, [at(long=long)], **one).account
    assert (found.by_value.money.peak, found.by_value.money.low) == (10_400, 9_800)
    # Out at the opening: the rest of the minute is not of this account.
    found = run(calm | {20: (P, P + 900, P - 900, P, 0)}, [at(long=long)], **one).account
    assert found.by_value.money.drop == 2  # A point up and a point down in every calm minute.


@BOTH
def test_money_and_percent_may_fall_differently(long):
    """200 of 10 000 is more in percent; 230 of 12 000 is more in money."""
    bars = flat(0, 200, P) | {
        3: (P, P, P - 200, P, 0),
        13: (P, P + 2_200, P, P, 0),
        23: (P, P, P - 230, P, 0),
    }
    signals = [
        at("a", 0, long=long),
        at("b", 10, target=P + 2_200, long=long),
        at("c", 20, stop=P - 230, long=long),
    ]
    found = run(bars, signals, long=long, size=("lot", "1"), commission="0").account.by_balance
    assert (found.money.drop, found.money.peak) == (230, 12_000)
    assert (found.percent.drop, found.percent.peak) == (200, 10_000)


@BOTH
def test_the_worst_day_begins_when_it_is_told(long):
    """The trade gains 300 before minute 5 and loses all of it and 200 more after."""
    bars = flat(0, 4, P) | {4: (P, P + 300, P, P + 300, 0), 5: (P + 300, P + 300, P - 200, P, 0)}
    bars |= flat(6, 60, P)
    one = {"long": long, "size": ("lot", "1"), "commission": "0"}
    found = run(bars, [at(long=long)], days=[0, 5 * M, 30 * M], **one).account.days.worst
    assert (found.start_us, found.start, found.low) == (5 * M, 10_300, 9_800)
    found = run(bars, [at(long=long)], days=[0, 6 * M], **one).account.days.worst
    assert (found.start_us, found.start, found.low) == (0, 10_000, 9_800)


# The end of an account.


@BOTH
def test_an_account_without_money_stops(long):
    """One lot against 1000 USD: a fall of 1000 points takes everything before the stop."""
    bars = flat(0, 4, P) | {4: (P - 500, P - 400, P - 1_010, P - 450, 0)} | flat(5, 60, P)
    signals = [at("a", 0, P - 1_500, long=long), at("b", 6, long=long), at("c", 7, long=long)]
    options = {"long": long, "size": ("lot", "1"), "balance": "1000.00", "leverage": None}
    found = run(bars, signals, slippage=3, commission="1", **options)
    (trade,) = found.engine.trades
    assert [(e.kind, e.place) for e in trade.exits] == [("account_stopped", 4)]
    assert found.balance == 1_000 - 2 - 1_016
    assert found.account.stopped_us == 4 * M
    assert found.skipped == [("b", "account_stopped"), ("c", "account_stopped")]
    # The target of the same minute does not save it: the low may have been first.
    bars[4] = (P, P + 400, P - 1_010, P, 0)
    assert run(bars, signals, commission="0", **options).balance == -10
    # A dollar is still an account.
    bars[4] = (P, P, P - 999, P, 0)
    assert run(bars, signals, commission="0", **options).account.stopped_us is None


@BOTH
def test_a_gap_may_take_more_than_there_is(long):
    bars = flat(0, 4, P) | {4: (P - 1_200, P - 1_100, P - 1_300, P - 1_200, 0)} | flat(5, 60, P)
    options = {"long": long, "size": ("lot", "1"), "balance": "1000.00", "leverage": None}
    found = run(
        bars, [at("a", long=long), at("b", 4, P - 1_500, long=long)], commission="0", **options
    )
    assert (found.balance, found.account.stopped_us) == (-200, 4 * M)
    assert found.skipped == [("b", "account_stopped")]


@BOTH
def test_years_apart_are_one_account(long):
    """The trade open before the hole is closed by its last price; the next year goes on."""
    first = flat(0, 10, P) | {9: (P, P, P - 50, P - 40, 0)}
    second = flat(500, 560, P) | {505: (P, P, P - 200, P, 0)}
    signals = [at("a", 5, long=long), at("b", 501, long=long)]
    found = run([first, second], signals, long=long, size=("lot", "1"), commission="0")
    assert [[e.kind for e in t.exits] for t in found.engine.trades] == [["data_end"], ["stop"]]
    assert found.balance == 10_000 - 40 - 200
    assert found.engine.open == []


@BOTH
def test_a_trade_left_open_has_only_paid_its_entry(long):
    found = run(flat(0, 10, P), [at(long=long)], long=long)
    assert [kind for kind, *_ in found.rows] == ["entry", "commission"]
    assert len(found.engine.open) == 1


@BOTH
def test_an_unknown_end_moves_no_money(long):
    """Only in research: the commission of the entry was paid, the result is not known."""
    bars, breaks = flat(0, 5, P) | flat(20, 60, P), ((5, "gap"),)
    found = run(bars, [at(long=long)], long=long, mode="research", breaks=breaks)
    assert [kind for kind, *_ in found.rows] == ["entry", "commission", "unknown"]
    assert found.balance == D("9998.32")


@pytest.mark.parametrize(
    "wrong", [{"balance": D(0)}, {"places": 0}, {"leverage": 0}, {"balance": D(-5)}]
)
def test_terms_are_checked(wrong):
    usual = {"balance": D(100), "sizing": Sizing("lot", D(1)), "costs": Costs(D(0))}
    with pytest.raises(ValueError, match="backtest_terms"):
        Terms(**usual | wrong)


def test_the_largest_lot_is_told():
    pair = Pair("EURUSD", 5, 10, lots=Lots(most=D("0.10")))
    found = run(flat(0, 60, P), [at()], pair=pair)
    assert found.rows[0][1] == "0.10"
    assert "largest_lot" in found.engine.trades[0].marks
