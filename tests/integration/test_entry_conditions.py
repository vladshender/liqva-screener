"""Entries allowed only in some hours or with a larger timeframe, against a literal recount."""

from collections import Counter
from dataclasses import replace
from functools import partial
from itertools import islice

import pytest

from liqva import fx_study, hypothesis_context, hypothesis_run, hypothesis_trades
from liqva.domain.trade_statistics import CURRENT, InR
from liqva.domain.v2 import TimeRange
from liqva.hypothesis_history import CONTEXT_FILE, TRADES_FILE
from liqva.hypothesis_life import Known
from tests.integration import test_trades as recount
from tests.integration.long_market import FVG, SWEEP, export, store, wall
from tests.integration.short_years import pin
from tests.integration.test_long_life import lines
from tests.integration.test_trades import PLANS, asked, compare_numbers, expected, told, world
from tests.integration.trade_market import AUTUMN, EURUSD, HOLD, RULES, offer, trades, with_spread
from tests.unit import context_reference, entry_reference
from tests.unit.test_fx_m1 import MIN, us
from tests.unit.test_hypothesis_pooled import named

HOUR = 60 * MIN
TREND = {"timeframe_s": 14_400, "condition": "trend", "bars": 3}
ZONE = {"timeframe_s": 900, "condition": "fvg_zone", "bars": 200}
BEGINS = us(2024, 10, 20, 21)  # A week of history before it answers every layer.
MORNING = {"city": "new_york", "start": "03:30", "end": "11:00"}
NIGHT = {"city": "london", "start": "19:00", "end": "02:00"}


def required(*layers):
    return {"context": list(layers), "context_required": True}


@pytest.fixture(scope="module")
def autumn(tmp_path_factory):
    """Europe and then the USA change their clocks. A gap, a silence and a day that is not loaded."""
    gone = set(range(us(2024, 10, 23, 6), us(2024, 10, 23, 6) + 90 * MIN, MIN))
    gone |= set(range(us(2024, 11, 6, 14), us(2024, 11, 6, 14) + 4 * MIN, MIN))
    lost = us(2024, 11, 12, 6), us(2024, 11, 13, 6)
    parts = [TimeRange(AUTUMN.start_us, lost[0]), TimeRange(lost[1], AUTUMN.end_us)]
    data = [with_spread(export(part, 11 + n, gone)) for n, part in enumerate(parts)]
    return world(tmp_path_factory.mktemp("autumn"), EURUSD, data, AUTUMN)


class Rules:
    """The conditions of a request asked about any candle, from the raw minutes."""

    def __init__(self, place, req):
        self.long, self.known = req.direction == "long", {}
        self.request = req.model_dump()
        self.hours = self.request.get("hours")
        needed = req.context if req.context_required else ()
        first, end = place.period.start_us, place.period.end_us
        self.layers = [
            (
                item,
                place.rows(item.timeframe_s, self.long),
                context_reference.trading(item.timeframe_s, first, end, place.book.sessions),
            )
            for item in needed
        ]
        self.closes = {row.start: row.close for row in place.rows(req.observation_tf_s, self.long)}

    def states(self, candle, decision):
        """One after another, but only for candles inside the hours: the rest is refused anyway."""
        found = []
        for item, rows, grid in self.layers:
            question = context_reference.Question(
                item.timeframe_s, rows, grid, decision, self.closes[candle]
            )
            found.append(getattr(question, item.condition)(item.bars)[0])
        return found

    def refused(self, candle, decision):
        if (candle, decision) not in self.known:
            outside = self.hours is not None and not entry_reference.inside(self.hours, decision)
            states = [] if outside else self.states(candle, decision)
            self.known[candle, decision] = entry_reference.refused(self.hours, decision, states)
        return self.known[candle, decision]


def random_of(rules):
    """In place of the random entries of any candle of the hour of UTC."""

    def random(book, line, usable, own, period, seed, step, long, rule):
        if rules.refused(own, line["decision_us"]) is not None:
            return None
        risk, reward = (abs(line["price"] - line[name]) for name in ("stop", "target"))
        sign = 1 if long else -1
        hour = entry_reference.hour_of(rules.hours, own)
        allowed, able = set(), {}
        for start, decision in usable.items():
            if entry_reference.hour_of(rules.hours, start) != hour:
                continue
            if rules.refused(start, decision) is not None:
                continue
            allowed.add(start)
            minute = book.entry(decision, *rule[:2])
            if start != own and minute is not None and book.quotes[minute][4] < risk:
                able[start] = decision, minute
        if len(able) < 100:
            return None
        order = entry_reference.drawn(rules.hours, period, HOUR // step, step, allowed, own, seed)
        ends, total = Counter(), 0
        for start in islice(
            (start for start in order if start in able), min(len(able), recount.MOST)
        ):
            decision, minute = able[start]
            price = book.quotes[minute][0]
            end, _, _, points, _ = book.follow(
                minute, decision, long, price - sign * risk, price + sign * reward, *rule
            )
            ends[end] += 1
            total += points or 0
        return ends, total

    return random


CASES = {
    "hours": {"hours": MORNING},
    "over midnight": {"hours": NIGHT},
    "one layer": required(TREND),
    "two layers": required(TREND, {**ZONE, "bars": 60}),
    "hours and a layer": {"hours": NIGHT, **required(TREND)},
}


# The market of the tests has fewer than a thousand candles of an hour, so all of them are taken.
CHOSEN = ("hours", "one layer", "two layers")


def chosen(monkeypatch):
    """So few random entries that a trade has to choose them by their order."""
    few = partial(InR, rules=replace(CURRENT, random_most=100))
    monkeypatch.setattr(hypothesis_trades, "InR", few)


@pytest.mark.parametrize(
    "case, setup, side, plan, frames, begins",
    [
        ("hours", SWEEP, "long", 1, (900, 300), BEGINS),
        ("over midnight", FVG, "short", 3, (900, 300), BEGINS),
        ("one layer", SWEEP, "short", 2, (900, 300), BEGINS),
        ("two layers", SWEEP, "long", 1, (300, 60), BEGINS),
        ("hours and a layer", SWEEP, "long", 0, (300, 60), BEGINS),
    ],
)
def test_every_entry_and_random_entry_agrees_with_a_literal_recount(
    autumn, tmp_path, monkeypatch, case, setup, side, plan, frames, begins
):
    offer(monkeypatch, HOLD)
    if case in CHOSEN:
        chosen(monkeypatch)
        monkeypatch.setattr(recount, "MOST", 100)
    plan = PLANS[plan]
    req = asked(autumn, *frames, setup, side, plan, begins, **CASES[case])
    free = asked(autumn, *frames, setup, side, plan, begins)
    detail, evidence = trades(autumn.root, tmp_path / "run", req)
    _, before = trades(autumn.root, tmp_path / "free", free)
    events = tmp_path / "run" / "events.jsonl"
    assert events.read_bytes() == (tmp_path / "free" / "events.jsonl").read_bytes()
    rules, rows = Rules(autumn, req), []
    monkeypatch.setattr(recount, "random", random_of(rules))
    for candle, line in expected(autumn, req, detail, lines(tmp_path / "run"), plan):
        reason = rules.refused(candle, line["decision_us"])
        if reason is not None:
            line = {**{key: line[key] for key in ("candidate", "decision_us")}, "reason": reason}
        rows.append((candle, line))
    assert [told(line) for line in evidence] == [line for _, line in rows]
    identity = named(
        "hypothesis-comparison",
        recount.COMPARED,
        autumn.profile.instrument.id,
        frames[1],
        begins,
        autumn.period.end_us,
    )
    entered = compare_numbers(detail["trades"], rows, 10, plan["id"] == HOLD.id, identity)
    assert entered and any(line["random"] for _, line in entered)
    # Every entry is a trade or has one reason, and the reasons come in their order.
    counted = detail["trades"]["no_trade"]
    assert sum(counted.values()) + detail["trades"]["trades"] == len(evidence)
    first = ["outside_hours"] * ("hours" in case or "midnight" in case)
    first += ["condition_not_met", "condition_unknown"] * ("layer" in case)
    assert list(counted)[: len(first)] == first and all(counted[name] for name in first)
    # An allowed entry is the same trade as without the conditions; only its random ones differ.
    for line, other in zip(evidence, before, strict=True):
        if line["reason"] not in first:
            assert {k: v for k, v in line.items() if k != "random"} == {
                k: v for k, v in other.items() if k != "random"
            }


def test_a_required_run_trades_the_group_that_meets_the_condition(autumn, tmp_path):
    for number, layers in enumerate(([TREND], [TREND, ZONE])):
        parts = []
        for name, more in (("divided", {"context": layers}), ("required", required(*layers))):
            directory = tmp_path / f"{name}{number}"
            frames = (300, 60) if number else (900, 300)
            req = asked(autumn, *frames, SWEEP, "long", PLANS[1], BEGINS, **more)
            parts.append((directory, *trades(autumn.root, directory, req)))
        (one, divided, every), (two, needed, evidence) = parts
        # The evidence of the layers is the same: every entry is asked, whatever comes of it.
        assert (one / CONTEXT_FILE).read_bytes() == (two / CONTEXT_FILE).read_bytes()
        states = {x["candidate"]: x["layers"] for x in lines(one, CONTEXT_FILE)}
        met = {k for k, v in states.items() if all(layer["state"] == "match" for layer in v)}
        assert {x["candidate"] for x in every if x["reason"] is None} & met == {
            x["candidate"] for x in evidence if x["reason"] is None
        }
        whole = divided["context"]["both" if number else "layers"]
        group = (whole if number else whole[0])["groups"]["match"]
        assert needed["trades"]["trades"] == group["trades"] > 0
        assert needed["trades"]["net"]["mean_r"] == group["net"]["mean_r"]
        assert needed["trades"]["net"]["known"] == group["net"]["known"]
        assert needed["trades"]["median_stop_pips"] == group["median_stop_pips"]
        refused = needed["trades"]["no_trade"]
        assert refused["condition_not_met"] + refused["condition_unknown"] == len(every) - len(met)
        assert "both" not in needed["context"]
        for layer, other in zip(needed["context"]["layers"], divided["context"]["layers"]):
            assert "groups" not in layer and layer.items() <= other.items()


@pytest.fixture
def watched(monkeypatch):
    """Which random candles a run allowed, and those that every entry met in their order."""
    allowed, met = {}, {}
    judge, order = hypothesis_trades.Trades._allowed, hypothesis_trades.random_order_of
    starts = {}

    def noted(self, candles):
        found = judge(self, candles)
        starts.update({index: start for start, index in found.items()})
        allowed.update({self.market.bars[i][2]: start in found for start, i in candles.items()})
        return found

    def drawn(identity, bar_us, places, own):
        for index in order(identity, bar_us, places, own):
            met.setdefault(bar_us, []).append(starts[index])
            yield index

    monkeypatch.setattr(hypothesis_trades.Trades, "_allowed", noted)
    monkeypatch.setattr(hypothesis_trades, "random_order_of", drawn)

    def take():
        found = dict(allowed), dict(met)
        allowed.clear()
        met.clear()
        return found

    return take


def test_no_later_minute_allows_or_refuses_anything(tmp_path, watched):
    period = TimeRange(us(2025, 1, 5, 22), us(2025, 1, 31, 22))
    ours = with_spread(export(period, 3)).split(b"\r\n")
    theirs = with_spread(export(period, 4, start=111_000), 9).split(b"\r\n")
    moment = us(2025, 1, 21, 13, 7)
    edge = wall(moment)
    mixed = [r for r in ours[1:] if r and r[:16] < edge]
    mixed += [r for r in theirs[1:] if r and r[:16] >= edge]
    found = []
    for name, rows in (("full", ours), ("changed", [ours[0], *mixed, b""])):
        root = store(tmp_path / name, b"\r\n".join(rows))
        place = type("Place", (), {"root": root, "profile": EURUSD, "period": period})
        rule = {"hours": MORNING, **required(TREND)}
        req = asked(place, 900, 300, SWEEP, "long", PLANS[1], **rule)
        _, evidence = trades(root, tmp_path / name / "run", req)
        gate = ("outside_hours", "condition_not_met", "condition_unknown")
        entries = [
            (x["decision_us"], x["reason"] if x["reason"] in gate else None)
            for x in evidence
            if int(x["decision_us"]) <= moment
        ]
        candles, _ = watched()
        found.append((entries, {k: v for k, v in candles.items() if k <= moment}, candles))
    (entries, early, whole), (again, same, other) = found
    assert entries == again and len({reason for _, reason in entries}) >= 3
    # A pool is asked only for hours with a trade, and trades after the moment may differ.
    common = early.keys() & same.keys()
    assert len(common) > 500 and {early[k] for k in common} == {True, False}
    assert all(early[k] == same[k] for k in common)
    assert whole != other


@pytest.mark.parametrize("rule", [{"hours": MORNING}, required(TREND)])
def test_one_candle_changes_only_the_entries_that_met_it(
    autumn, tmp_path, monkeypatch, watched, rule
):
    chosen(monkeypatch)  # With all possible ones every trade of the hour meets it.
    req = asked(autumn, 900, 300, SWEEP, "long", PLANS[1], BEGINS, **rule)
    _, before = trades(autumn.root, tmp_path / "all", req)
    _, met = watched()
    gone = Counter(start for starts in met.values() for start in starts).most_common(1)[0][0]
    pools = hypothesis_trades.LongLifeMarket.pools

    def fewer(self, period):
        return {
            hour: {start: i for start, i in pool.items() if start != gone}
            for hour, pool in pools(self, period).items()
        }

    monkeypatch.setattr(hypothesis_trades.LongLifeMarket, "pools", fewer)
    _, after = trades(autumn.root, tmp_path / "fewer", req)
    by_decision = {int(e["decision_us"]): int(e["event_time_us"]) for e in lines(tmp_path / "all")}
    changed = 0
    for one, two in zip(before, after, strict=True):
        candle = by_decision[int(one["decision_us"])]
        if gone in met.get(candle, ()):
            changed += one != two
        else:
            assert one == two
    assert 0 < changed < len(met)


def test_ninety_nine_random_candles_are_too_few(autumn, tmp_path, monkeypatch):
    judge, sizes = hypothesis_trades.Trades._allowed, {}

    def cut(self, candles):
        """The allowed candles that could be entered whatever the stop is, so many of them."""
        found = judge(self, candles)
        entered = {event.event_time_us for event in self.result.events}
        easy = [
            start
            for start, i in found.items()
            if start not in entered
            and (at := self.minutes.entry(self.market.bars[i][2])) is not None
            and self.minutes.spreads[at] == 0
        ]
        sizes[count] = min(len(easy), count)
        return {start: found[start] for start in easy[:count]}

    monkeypatch.setattr(hypothesis_trades.Trades, "_allowed", cut)
    shares = with_spread(export(AUTUMN, 11), choices=(0, 0, 0, 0, 0, 1))
    place = world(tmp_path, EURUSD, [shares], AUTUMN)
    req = asked(place, 900, 300, SWEEP, "long", PLANS[1], hours=MORNING)
    for count in (99, 100):
        detail, evidence = trades(place.root, tmp_path / str(count), req)
        entered = [line for line in evidence if line["reason"] is None]
        assert sizes[count] == count and entered
        assert all((line["random"] is None) == (count == 99) for line in entered)
        few = detail["trades"]["few_random_candles"]
        assert few == (len(entered) if count == 99 else 0)
        assert detail["trades"]["net"]["against_random"]["pairs"] == len(entered) - few


@pytest.mark.parametrize("late", [0, 1])
def test_a_layer_candle_counts_from_the_moment_it_is_known(autumn, tmp_path, monkeypatch, late):
    """Known exactly at a decision it is used; a microsecond later it is not, for any candle."""
    release, asked_of = Known.load, []

    def later(self, count):
        release(self, count)
        self.rows = [
            hypothesis_trades.replace(row, available_at_us=row.available_at_us + late)
            for row in self.rows
        ]

    monkeypatch.setattr(Known, "load", later)
    answer = hypothesis_context._Seen.answer

    def noted(self, decision_us, *rest):
        verdict = answer(self, decision_us, *rest)
        last = self.candles.known[-1].available_at_us if self.candles.known else 0
        due = [r for r in self.candles.rows if r.available_at_us - late == decision_us]
        asked_of.append((bool(due), last == decision_us))
        return verdict

    monkeypatch.setattr(hypothesis_context._Seen, "answer", noted)
    req = asked(autumn, 900, 300, SWEEP, "long", PLANS[1], BEGINS, **required(TREND))
    _, evidence = trades(autumn.root, tmp_path / "run", req)
    at_once = [used for due, used in asked_of if due]
    # Far more candles than entries: random ones are asked by the same clock.
    assert len(at_once) > 100 and len(asked_of) > 5 * len(evidence)
    assert set(at_once) == {late == 0}


def test_no_trade_at_all_is_a_result(autumn, tmp_path):
    _, free = trades(
        autumn.root, tmp_path / "all", asked(autumn, 900, 300, SWEEP, "long", PLANS[1])
    )
    busy = {f"{entry_reference.wall('london', int(x['decision_us'])):%H:%M}" for x in free}
    clock = [f"{minute // 60:02}:{minute % 60:02}" for minute in range(1440)]
    start = next(m for m in range(1435) if not busy & set(clock[m : m + 5]))
    never = {"city": "london", "start": clock[start], "end": clock[start + 5]}
    req = asked(autumn, 900, 300, SWEEP, "long", PLANS[1], hours=never)
    detail, evidence = trades(autumn.root, tmp_path / "run", req)
    told_of = detail["trades"]
    assert told_of["no_trade"]["outside_hours"] == told_of["entries"] == len(evidence) > 0
    assert told_of["trades"] == 0 and told_of["net"]["mean_r"] is None
    assert told_of["net"]["against_random"]["difference_r"] is None


def test_years_add_up_and_repeat_the_same_bytes(tmp_path, monkeypatch):
    years = {
        2024: TimeRange(us(2024, 12, 1, 22), us(2025, 1, 1)),
        2025: TimeRange(us(2025, 1, 1), us(2025, 1, 31, 22)),
    }
    monkeypatch.setattr(hypothesis_run, "year_range", years.__getitem__)
    monkeypatch.setattr(fx_study, "MIN_COVERAGE", 50)
    period = TimeRange(years[2024].start_us, years[2025].end_us)
    root = store(tmp_path, with_spread(export(period, 12)))
    place = type("Place", (), {"root": root, "profile": EURUSD, "period": period})
    rule = {"hours": MORNING, **required(TREND)}
    req = asked(place, 900, 300, SWEEP, "long", PLANS[1], years=[2024, 2025], **rule)
    assert pin(root, EURUSD).items() <= req.model_dump().items() and RULES[SWEEP]
    whole, evidence = trades(root, tmp_path / "years", req)
    parts = [trades(root, tmp_path / str(y), req.of_year(y)) for y in req.years]
    assert evidence == [line for _, own in parts for line in own]
    for name in ("entries", "trades"):
        assert whole["trades"][name] == sum(detail["trades"][name] for detail, _ in parts) > 0
    counted = Counter()
    for detail, _ in parts:
        counted.update(detail["trades"]["no_trade"])
    assert whole["trades"]["no_trade"] == counted
    assert list(whole["trades"]["no_trade"])[0] == "outside_hours"
    assert whole["context"]["entries"] == len(evidence)
    assert all("groups" not in layer for layer in whole["context"]["layers"])
    trades(root, tmp_path / "again", req)
    for name in ("result.json", TRADES_FILE, CONTEXT_FILE):
        assert (tmp_path / "years" / name).read_bytes() == (tmp_path / "again" / name).read_bytes()
