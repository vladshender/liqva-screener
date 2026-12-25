"""Runs with a plan: the future, a mirrored market, years, layers of context and requests."""

from collections import Counter
from decimal import Decimal
from fractions import Fraction

from pydantic import ValidationError
import pytest

from liqva import fx_study, fx_ticks, hypothesis_run, hypothesis_trades
from liqva.domain.plans import PLANS
from liqva.domain.setups import SETUPS
from liqva.domain.v2 import TimeRange
from liqva.hypothesis_history import CONTEXT_FILE, TRADES_FILE
from liqva.hypothesis_run import HypothesisRequest
from tests.integration.long_market import END, FVG, START, SWEEP, export, store, two_files, wall
from tests.integration.short_years import pin
from tests.integration.test_long_life import lines
from tests.integration.trade_market import EURUSD, HOLD, READY, RULES, offer, trades, with_spread
from tests.unit.test_fx_m1 import MIN, us

YEARS = {2024: TimeRange(START, us(2025, 1, 1)), 2025: TimeRange(us(2025, 1, 1), END)}
LAYERS = [
    {"timeframe_s": 28_800, "condition": "fvg_zone", "bars": 24},
    {"timeframe_s": 14_400, "condition": "trend", "bars": 3},
]


@pytest.fixture(scope="module")
def market(tmp_path_factory):
    files = [with_spread(data) for data in two_files()]
    return store(tmp_path_factory.mktemp("trades"), *files)


def body(root, setup=FVG, side="long", plan=READY[0], start=START, end=END, **changes):
    return {
        **pin(root, EURUSD),
        "start_us": str(start),
        "end_us": str(end),
        "direction": side,
        "zone_tf_s": 3600,
        "observation_tf_s": 300,
        "setup": setup,
        "parameters": RULES[setup],
        **({} if plan is None else {"plan": plan if isinstance(plan, dict) else {"id": plan}}),
        **changes,
    }


def asked(root, *args, **options):
    return HypothesisRequest.model_validate(body(root, *args, **options))


def without(line, *names):
    return {key: value for key, value in line.items() if key not in ("candidate", *names)}


@pytest.mark.parametrize("setup, side", [(FVG, "short"), (SWEEP, "long")])
def test_no_later_minute_changes_a_trade_or_its_levels(tmp_path, monkeypatch, setup, side):
    """The future is another market with the same hours: only what is still open may change."""
    offer(monkeypatch, HOLD)
    period = TimeRange(us(2025, 1, 5, 22), us(2025, 1, 17, 22))
    ours = with_spread(export(period, 3)).split(b"\r\n")
    theirs = with_spread(export(period, 4, start=111_000), 9).split(b"\r\n")

    def seen(name, rows):
        root = store(tmp_path / name, b"\r\n".join(rows))
        found = {}
        for plan in (*READY, HOLD.id):
            req = asked(root, setup, side, plan, period.start_us, period.end_us)
            found[plan] = trades(root, tmp_path / name / plan, req)[1]
        return found

    full = seen("full", ours)
    [first, *_] = [
        int(line["net"]["minute_us"])
        for line in full[READY[1]][len(full[READY[1]]) // 2 :]
        if line["reason"] is None
    ]
    changed_any = False
    # At once after the last minute of a trade, and at a moment that no trade has chosen.
    for number, moment in enumerate((first + MIN, us(2025, 1, 14, 13, 7))):
        edge = wall(moment)
        rows = [r for r in ours[1:] if r and r[:16] < edge]
        rows += [r for r in theirs[1:] if r and r[:16] >= edge]
        changed = seen(str(number), [ours[0], *rows, b""])
        for plan, before in full.items():
            after = changed[plan]
            for kept in ("levels", "trades"):
                pair = []
                for lines_of in (before, after):
                    known = [
                        x for x in lines_of if int(x.get("entry_us", x["decision_us"])) < moment
                    ]
                    if kept == "levels":
                        pair.append([without(x, "gross", "net", "nights", "random") for x in known])
                        continue
                    pair.append(
                        [
                            without(x, "random")
                            for x in known
                            if x["reason"] is None
                            and all(int(x[way]["minute_us"]) < moment for way in ("gross", "net"))
                            and x["net"]["end"] != "unknown"
                        ]
                    )
                # A trade that was still open is absent from one side or the other.
                if kept == "trades":
                    common = {x["decision_us"] for x in pair[0]} & {
                        x["decision_us"] for x in pair[1]
                    }
                    closed = {
                        x["decision_us"]
                        for x in pair[0]
                        if max(int(x[w]["minute_us"]) for w in ("gross", "net")) < moment
                    }
                    assert common == closed
                assert pair[0] and pair[0] == pair[1]
            changed_any |= before != after
    assert changed_any


def upside_down(data):
    """Prices around 1.10000: what was a high is a low. One minute that nobody enters has a spread,
    otherwise a run would have no result after it."""
    header, *rows = data.split(b"\r\n")
    told = []
    for row in rows:
        if row:
            day, clock, opening, high, low, close, *rest = row.split(b"\t")
            values = (
                b"%d.%05d" % divmod(220_000 - int(price.replace(b".", b"")), 100_000)
                for price in (opening, low, high, close)
            )
            told.append(b"\t".join([day, clock, *values, *rest]))
    return b"\r\n".join([header, *told]) + b"\r\n"


def lone(data):
    """No spread at all but in the first minute."""
    rows = data.split(b"\r\n")
    rows[1] = rows[1].rsplit(b"\t", 1)[0] + b"\t1"
    return b"\r\n".join(rows)


@pytest.mark.parametrize("setup", [FVG, SWEEP])
def test_a_long_on_mirrored_prices_is_a_short(tmp_path, monkeypatch, setup):
    offer(monkeypatch, HOLD)
    first, second = two_files()
    straight = store(tmp_path / "straight", lone(first), second)
    mirrored = store(tmp_path / "mirrored", lone(upside_down(first)), upside_down(second))
    for plan in (*READY, HOLD.id):
        one, ours = trades(straight, tmp_path / f"s-{plan}", asked(straight, setup, "short", plan))
        two, theirs = trades(mirrored, tmp_path / f"m-{plan}", asked(mirrored, setup, "long", plan))
        assert len(ours) > 10 and len(ours) == len(theirs)
        for a, b in zip(ours, theirs, strict=True):
            assert without(a, "price", "stop", "target", "gross", "net") == without(
                b, "price", "stop", "target", "gross", "net"
            )
            for key in ("price", "stop", "target"):
                assert (key in a) == (key in b)
                assert key not in a or int(a[key]) + int(b[key]) == 220_000
            for way in ("gross", "net") if a["reason"] is None else ():
                told, other = dict(a[way]), dict(b[way])
                prices = told.pop("price"), other.pop("price")
                assert told == other
                assert prices == (None, None) or sum(map(int, prices)) == 220_000
        assert {k: v for k, v in one["trades"].items() if k != "evidence_sha256"} == {
            k: v for k, v in two["trades"].items() if k != "evidence_sha256"
        }


def test_a_repeat_gives_the_same_bytes_whatever_the_parts_of_a_reading_are(
    market, tmp_path, monkeypatch
):
    req = asked(market, SWEEP, "short", READY[2], context=LAYERS)
    trades(market, tmp_path / "one", req)
    trades(market, tmp_path / "two", req)
    original = hypothesis_trades.Trades.__init__

    def small(self, *args):
        original(self, *args[:-1], 7_000 * MIN)  # Not a multiple of anything.

    monkeypatch.setattr(hypothesis_trades.Trades, "__init__", small)
    trades(market, tmp_path / "three", req)
    names = {path.name for path in (tmp_path / "one").iterdir()}
    assert names == {"events.jsonl", "result.json", CONTEXT_FILE, TRADES_FILE}
    for name in names:
        first = (tmp_path / "one" / name).read_bytes()
        assert first == (tmp_path / "two" / name).read_bytes()
        assert first == (tmp_path / "three" / name).read_bytes()


def mean_difference(rows):
    values = []
    for row in rows:
        if row["reason"] is None and row["net"]["points"] is not None and row["random"]:
            risk = abs(int(row["price"]) - int(row["stop"]))
            ends = {end: int(count) for end, count in row["random"]["ends"].items()}
            known = sum(ends.values()) - ends["unknown"]
            points = Fraction(int(row["net"]["points"]))
            values.append((points - Fraction(int(row["random"]["points"]), known)) / risk)
    return sum(values) / len(values), len(values)


def close_to(text, value):
    assert abs(Fraction(Decimal(text)) - value) <= Fraction(1, 10**12)


def test_a_plan_changes_nothing_of_the_cases_and_their_context(market, tmp_path):
    """Layers divide the same entries; only what is counted about them is now in R."""
    plain, _ = trades(market, tmp_path / "plain", asked(market, SWEEP, plan=None, context=LAYERS))
    detail, evidence = trades(market, tmp_path / "plan", asked(market, SWEEP, context=LAYERS))
    assert (tmp_path / "plain" / "events.jsonl").read_bytes() == (
        tmp_path / "plan" / "events.jsonl"
    ).read_bytes()
    assert "comparison" not in detail
    assert {**detail["summary"], "interpretation": None} == {
        **plain["summary"],
        "interpretation": None,
    }
    # A plan enters every confirmed case, a layer without a plan only those with a target.
    states = {x["candidate"]: x["layers"] for x in lines(tmp_path / "plan", CONTEXT_FILE)}
    old = {x["candidate"]: x["layers"] for x in lines(tmp_path / "plain", CONTEXT_FILE)}
    assert set(old) <= set(states) == {x["candidate"] for x in evidence}
    assert all(states[key] == layers for key, layers in old.items())
    divided = 0
    for place, layer in enumerate(detail["context"]["layers"]):
        for state, group in layer["groups"].items():
            own = [x for x in evidence if states[x["candidate"]][place]["state"] == state]
            assert group["entries"] == len(own)
            assert group["trades"] == sum(x["reason"] is None for x in own)
            if group["net"]["against_random"]["pairs"]:
                value, count = mean_difference(own)
                assert group["net"]["against_random"]["pairs"] == count
                close_to(group["net"]["against_random"]["difference_r"], value)
        groups = layer["groups"]
        shown = [
            groups[state]["net"]["against_random"]["difference_r"] for state in ("match", "other")
        ]
        told = layer["match_minus_other"]["difference_r"]
        assert (told is None) == (None in shown)
        if told is not None:
            match, other = (Fraction(Decimal(text)) for text in shown)
            assert abs(Fraction(Decimal(told)) - (match - other)) <= Fraction(2, 10**12)
            divided += 1
    assert divided


@pytest.fixture
def two_years(monkeypatch):
    monkeypatch.setattr(hypothesis_run, "year_range", YEARS.__getitem__)
    monkeypatch.setattr(fx_study, "MIN_COVERAGE", 50)


def test_years_are_the_sum_of_their_trades(market, tmp_path, two_years):
    req = asked(market, SWEEP, "short", READY[1], years=[2024, 2025], context=LAYERS)
    total, evidence = trades(market, tmp_path / "years", req)
    assert {path.name for path in (tmp_path / "years").iterdir()} == {
        "result.json",
        CONTEXT_FILE,
        TRADES_FILE,
        "events-2024.jsonl.gz",
        "events-2025.jsonl.gz",
    }
    told, parts = [], []
    for row, year in zip(total["years"], req.years, strict=True):
        alone, own = trades(market, tmp_path / str(year), req.of_year(year))
        told += own
        parts.append(row["trades"])
        assert row["trades"] == {
            k: v for k, v in alone["trades"].items() if k in row["trades"]
        } and set(alone["trades"]) - set(row["trades"]) <= {"entries", "evidence_sha256"}
    assert told == evidence
    whole = total["trades"]
    assert whole["entries"] == len(evidence)
    assert "years_without_spread" not in whole
    assert whole["trades"] == sum(part["trades"] for part in parts)
    for way in ("gross", "net"):
        for end, count in whole[way]["ends"].items():
            assert count == sum(part[way]["ends"][end] for part in parts)
        known = [x for x in evidence if x["reason"] is None and x[way]["points"] is not None]
        values = [
            Fraction(int(x[way]["points"]), abs(int(x["price"]) - int(x["stop"]))) for x in known
        ]
        close_to(whole[way]["mean_r"], sum(values) / len(values))
        # So many pips are taken from every trade.
        for row in whole[way]["extra_costs"]:
            less = [
                (int(x[way]["points"]) - 10 * Fraction(row["pips"]))
                / abs(int(x["price"]) - int(x["stop"]))
                for x in known
            ]
            close_to(row["mean_r"], sum(less) / len(less))
    value, count = mean_difference(evidence)
    against = whole["net"]["against_random"]
    assert against["pairs"] == count
    close_to(against["difference_r"], value)


def test_a_year_without_a_spread_takes_the_result_after_it_away(tmp_path, two_years):
    """A file without spreads says nothing about costs, and no zero is written instead."""
    first, second = two_files()
    header, *rows = second.split(b"\r\n")
    edge = wall(YEARS[2025].start_us)
    old = b"\r\n".join([header, *(row for row in rows if row and row[:16] < edge)]) + b"\r\n"
    new = b"\r\n".join([header, *(row for row in rows if row[:16] >= edge)]) + b"\r\n"
    root = store(tmp_path, with_spread(first), with_spread(old), new)
    total, evidence = trades(
        root, tmp_path / "run", asked(root, SWEEP, plan=READY[0], years=[2024, 2025])
    )
    assert total["trades"]["net"] is None
    assert total["trades"]["net_reason"] == "no_spread"
    assert total["trades"]["years_without_spread"] == [2025]
    assert total["trades"]["gross"]["mean_r"] is not None
    kept = {year["year"]: year["trades"]["net"] for year in total["years"]}
    assert kept[2024] is not None and kept[2025] is None
    assert Counter(x["net"] is None for x in evidence if x["reason"] is None).keys() == {
        True,
        False,
    }


def faults(value):
    with pytest.raises(ValidationError) as found:
        HypothesisRequest.model_validate(value)
    return [(error["loc"], error["msg"]) for error in found.value.errors()]


def test_requests(market):
    req = asked(market, plan=READY[1])
    assert req.model_dump()["plan"] == {"id": READY[1], "parameters": {"multiple": 2}}
    assert "plan" not in asked(market, plan=None).model_dump()
    assert HypothesisRequest.model_validate(req.model_dump()) is not None
    # A setup of an earlier version offers no plan.
    old = {k: v for k, v in body(market).items() if k not in ("setup", "parameters")}
    old |= {"setup": "swing-sweep-reclaim-v1", "zone_tf_s": 300}
    old.pop("observation_tf_s")
    [(where, _)] = faults(old)
    assert where[0] == "plan"
    assert faults(body(market, plan="no-such-plan"))[0][0][0] == "plan"
    for numbers in ({"multiple": 0}, {"multiple": 11}, {"multiple": "2"}, {"other": 1}):
        assert faults(body(market, plan={"id": READY[1], "parameters": numbers}))
    assert faults(body(market, plan={"id": READY[0], "parameters": {"multiple": 2}}))


def test_every_offered_plan_is_known_and_no_plan_names_a_setup():
    offered = {plan for setup in SETUPS.values() for plan in setup.plans}
    assert offered == set(PLANS)
    assert {key for key, setup in SETUPS.items() if setup.plans} == {
        FVG,
        SWEEP,
        "session-sweep-reclaim-v1",
    }


def test_ticks_and_minute_bars_of_one_market_give_the_same_trades(tmp_path):
    """The spread of a minute is the smallest one of its ticks, as MT5 writes it."""
    from tests.integration.test_fx_ticks import PROFILE, row, source

    loaded = TimeRange(us(2025, 1, 5, 22), us(2025, 1, 17, 22))
    data, ticks = with_spread(export(loaded, 5)), []
    for minute in data.split(b"\r\n")[1:-1]:
        day, clock, *prices, _, _, spread = minute.decode().split("\t")
        opening, high, low, close = (int(price.replace(".", "")) for price in prices[:4])
        for second, bid in enumerate((opening, high, low, close)):
            # One tick has the spread of the minute, the others have more.
            ask = bid + int(spread) + (0 if second == 2 else 7)
            at = f"{clock[:5]}:{second * 15:02}.000"
            texts = (f"{price // 100_000}.{price % 100_000:05}" for price in (bid, ask))
            ticks.append(row(at, *texts, day=day))
    bars = store(tmp_path / "bars", data)
    root = tmp_path / "ticks" / "fx-m1"
    (tmp_path / "ticks").mkdir()
    fx_ticks.ingest(root, source(tmp_path / "ticks.csv", *ticks), PROFILE)
    entry = next(iter(fx_ticks.active_study_series(root)))
    period = us(2025, 1, 7), us(2025, 1, 16)
    for setup, plan in ((FVG, READY[1]), (SWEEP, READY[2])):
        names = ("series_family", "series_id", "revision_id", "manifest_sha256")
        same = body(bars, setup, "short", plan, *period)
        there = HypothesisRequest.model_validate(same | {name: entry[name] for name in names})
        one, ours = trades(bars, tmp_path / f"b-{plan}", HypothesisRequest.model_validate(same))
        two, theirs = trades(root, tmp_path / f"t-{plan}", there)
        assert one["trades"]["trades"] >= 10
        assert [without(line, "random") for line in ours] == [
            without(line, "random") for line in theirs
        ]
        for side in ("gross", "net"):
            assert one["trades"][side]["ends"] == two["trades"][side]["ends"]
            assert one["trades"][side]["mean_r"] == two["trades"][side]["mean_r"]
