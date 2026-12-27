"""Trades of a run against a literal recount of every one from the lines of a file."""

from collections import Counter
from dataclasses import dataclass, replace
from datetime import datetime, timezone
from decimal import Decimal
from fractions import Fraction
from itertools import islice
from random import Random

import pytest

from liqva import fx_m1
from liqva.domain.v2 import TimeRange
from liqva.hypothesis_run import HypothesisRequest
from tests.integration.long_market import END, FVG, START, SWEEP, export, two_files
from tests.integration.test_long_life import lines
from tests.integration.trade_market import (
    AUTUMN,
    EURUSD,
    HOLD,
    READY,
    RULES,
    USDJPY,
    autumn,
    offer,
    trades,
    with_spread,
)
from tests.integration.short_years import pin
from tests.unit import context_reference, long_life_reference, trade_reference
from tests.unit.long_life_reference import DAY, MIN
from tests.unit.test_fx_m1 import us, write
from tests.unit.test_hypothesis_pooled import named

DAY_US = DAY * 1_000_000
MOST = 1000  # Random entries of a trade.
COMPARED = "same-hour-100-paired-day-bootstrap-2000-p2.5-p97.5-min30-v2"


@dataclass
class World:
    root: object
    profile: object
    files: list
    period: TimeRange
    book: trade_reference.Market
    final: dict

    def __post_init__(self):
        self.kept = {}

    def rows(self, tf, long):
        """Candles of the reference, turned so that every entry is a Long."""
        if (tf, long) not in self.kept:
            first, end = self.period.start_us, self.period.end_us
            days = [datetime.fromtimestamp(v // 10**6, timezone.utc).date() for v in (first, end)]
            edges = [e for e in context_reference.edges(tf, *days) if first <= e <= end]
            quotes = {m: values[:4] for m, values in self.book.quotes.items()}
            self.kept[tf, long] = long_life_reference.read(
                edges, quotes, self.book.status, self.final, "long" if long else "short", tf >= DAY
            )
        return self.kept[tf, long]


def world(tmp, profile, files, period):
    root = tmp / "fx-m1"
    for number, data in enumerate(files):
        fx_m1.ingest(root, write(tmp, f"{number}.csv", data), profile)
    with fx_m1.reader(root) as reader:
        key = pin(root, profile)
        revision = reader.revision(key["series_id"], key["revision_id"])
        _, status, final = fx_m1.minute_statuses(
            profile,
            period,
            reader.loaded(revision),
            lambda bounds: reader.minutes(revision, bounds),
            stable_release=True,
        )
    around = TimeRange(period.start_us - 40 * DAY_US, period.end_us + 90 * DAY_US)
    sessions = [(s.start_us, s.end_us) for s in fx_m1.sessions(profile, around)]
    quotes = trade_reference.parse(*files)
    book = trade_reference.Market(quotes, sessions, status, period.end_us)
    return World(root, profile, files, period, book, final)


@pytest.fixture(scope="module")
def euro(tmp_path_factory):
    """Christmas, the New Year and three days that are partly not loaded."""
    files = [with_spread(data) for data in two_files()]
    return world(tmp_path_factory.mktemp("euro"), EURUSD, files, TimeRange(START, END))


@pytest.fixture(scope="module")
def japan(tmp_path_factory):
    return world(tmp_path_factory.mktemp("japan"), USDJPY, [autumn()], AUTUMN)


def asked(place, zone, entry, setup, side, plan=None, start=None, end=None, **changes):
    values = {
        **pin(place.root, place.profile),
        "start_us": str(start or place.period.start_us),
        "end_us": str(end or place.period.end_us),
        "direction": side,
        "zone_tf_s": zone,
        "observation_tf_s": entry,
        "setup": setup,
        "parameters": RULES[setup],
        **({} if plan is None else {"plan": plan}),
        **changes,
    }
    return HypothesisRequest.model_validate(values)


def expected(place, req, detail, events, plan):
    """What every line of evidence and every number must be, from the raw minutes."""
    book, long = place.book, req.direction == "long"
    spec, step = req.parameters.model_dump(), req.observation_tf_s * 1_000_000
    entry_rows = place.rows(req.observation_tf_s, long)
    sign, digits = 1 if long else -1, place.profile.digits
    period = TimeRange(int(req.start_us), int(req.end_us))
    seed = named(
        "hypothesis-comparison",
        COMPARED,
        place.profile.instrument.id,
        req.observation_tf_s,
        period.start_us,
        period.end_us,
    )
    # Which candles could carry a random entry: the last quoted one of what became known together.
    batches = {}
    for row in entry_rows:
        if row.start >= period.start_us:
            batches.setdefault(row.release, []).append(row)
    usable = {}
    for release, batch in batches.items():
        last = [n for n, row in enumerate(batch) if row.kind == "quoted"]
        if last and all(row.kind in ("silent", "gap") for row in batch[last[-1] + 1 :]):
            usable[batch[last[-1]].start] = release
    closes = [(row.release, row.close) for row in entry_rows if row.kind == "quoted"]

    def points(price):
        return int(Decimal(price).scaleb(digits))

    zones, rows = {}, []
    for event in events:
        if event.get("zone") is not None:
            zones[event["candidate"]] = event["zone"]
        if event["state"] not in ("tracking", "no_target"):
            continue
        decision, candle = int(event["decision_us"]), int(event["event_time_us"])
        stop = event.get("stop") or zones[event["candidate"]]["lower" if long else "upper"]
        line = {"candidate": event["candidate"], "decision_us": decision, "reason": "no_quote"}
        rows.append((candle, line))
        minute = book.entry(decision, spec["target_bars"], step)
        if minute is None:
            continue
        price, stop, target = book.quotes[minute][0], points(stop), None
        line |= {"entry_us": minute, "price": price, "spread": book.quotes[minute][4]}
        if plan["id"] == "nearest-swing-v1":
            target = event.get("target") and points(event["target"]["price"])
        elif plan["id"] == "risk-multiple-v1":
            target = price + plan["parameters"]["multiple"] * (price - stop)
        elif plan["id"] == "setup-swing-v1":
            close = next(c for release, c in reversed(closes) if release <= decision)
            target = trade_reference.swing(
                place.rows(req.zone_tf_s, long),
                decision,
                req.zone_tf_s,
                spec,
                close,
                book.quotes,
                long,
            )
            target = None if target is None else sign * target
        else:
            stop -= sign * plan["parameters"]["more"]
            target = price + 3 * (price - stop)
            if abs(price - stop) > 400:
                line["reason"] = "too_wide"
                continue
        if target is None:
            line["reason"] = "no_target"
            continue
        line |= {"stop": stop, "target": target}
        line["reason"] = book.refusal(minute, long, stop, target)
        if line["reason"]:
            continue
        rule = (spec["target_bars"], step, plan["id"] == HOLD.id)
        line["gross"], line["net"] = (
            book.follow(minute, decision, long, stop, target, *rule, costs)
            for costs in (False, True)
        )
        line["nights"] = book.slept(minute, line["net"][1])
        line["random"] = random(book, line, usable, candle, period, seed, step, long, rule)
    return rows


def random(book, line, usable, own, period, seed, step, long, rule):
    risk, reward = (abs(line["price"] - line[name]) for name in ("stop", "target"))
    sign = 1 if long else -1
    first, last = period.start_us // DAY_US, (period.end_us - 1) // DAY_US
    hour = own // (60 * MIN) % 24
    able = {}
    for start, decision in usable.items():
        if start // (60 * MIN) % 24 == hour and start != own:
            minute = book.entry(decision, *rule[:2])
            if minute is not None and book.quotes[minute][4] < risk:
                able[start] = decision, minute
    if len(able) < 100:
        return None
    slots = 60 * MIN // step
    order = trade_reference.drawn(first, last - first + 1, slots, step, usable, own, seed)
    ends, total = Counter(), 0
    for start in islice((start for start in order if start in able), min(len(able), MOST)):
        decision, minute = able[start]
        if (key := (start, long, risk, reward, rule)) not in book.slots:
            price = book.quotes[minute][0]
            book.slots[key] = book.follow(
                minute, decision, long, price - sign * risk, price + sign * reward, *rule
            )
        end, _, _, points, _ = book.slots[key]
        ends[end] += 1
        total += points or 0
    return ends, total


def told(line, digits=None):
    """A line of evidence in the terms of the recount."""

    def number(value):
        return None if value is None else int(value)

    found = {key: number(line[key]) for key in line if key in ("decision_us", "entry_us", "price")}
    found |= {key: number(line[key]) for key in line if key in ("spread", "stop", "target")}
    found |= {key: line[key] for key in ("candidate", "reason")}
    if line["reason"] is None:
        found["nights"] = int(line["nights"])
        for name in ("gross", "net"):
            way = line[name]
            values = (number(way[key]) for key in ("minute_us", "price", "points"))
            found[name] = (way["end"], *values, way["doubtful"])
        own = line["random"]
        found["random"] = own and (
            Counter({end: int(count) for end, count in own["ends"].items() if int(count)}),
            int(own["points"]),
        )
    return found


def close_to(text, value):
    """Rounded only when it was written down."""
    if value is None:
        assert text is None
    else:
        assert abs(Fraction(Decimal(text)) - value) <= Fraction(1, 10**12)


def compare_numbers(trades_of_run, rows, pip, weeks, identity=None):
    entered = [(candle, line) for candle, line in rows if line["reason"] is None]
    risks = {id(line): abs(line["price"] - line["stop"]) for _, line in entered}
    assert trades_of_run["entries"] == len(rows)
    assert trades_of_run["trades"] == len(entered)
    reasons = Counter(line["reason"] for _, line in rows if line["reason"])
    assert {k: v for k, v in trades_of_run["no_trade"].items() if v} == reasons
    assert trades_of_run["interval_unit"] == ("weeks" if weeks else "days")
    assert trades_of_run["few_random_candles"] == sum(x["random"] is None for _, x in entered)
    assert trades_of_run["nights"] == {
        "trades": sum(line["nights"] > 0 for _, line in entered),
        "nights": sum(line["nights"] for _, line in entered),
    }
    for name in ("gross", "net"):
        shown = trades_of_run[name]
        plain = trade_reference.side(
            [
                (*(line[name][i] for i in (0, 3)), risks[id(line)], line[name][4])
                for _, line in entered
            ],
            pip,
        )
        for key in ("ends", "doubtful", "known"):
            assert shown[key] == plain[key]
        for key in ("mean_r", "median_r", "mean_win_r", "mean_loss_r", "worst_r"):
            close_to(shown[key], plain[key])
        close_to(shown["unknown_as_loss_r"], plain["unknown_as_loss_r"])
        assert shown["profitable"] == {
            "numerator": plain["profitable"],
            "denominator": plain["known"],
        }
        assert shown["without_best"]["removed"] == plain["without_best"][0]
        close_to(shown["without_best"]["mean_r"], plain["without_best"][1])
        for row, value in zip(shown["extra_costs"], plain["extra_costs"], strict=True):
            close_to(row["mean_r"], value)
    values, pairs = [], []
    for candle, line in entered:
        risk, points = risks[id(line)], line["net"][3]
        if points is None:
            continue
        values.append((candle, Fraction(points, risk)))
        if line["random"] is not None:
            ends, total = line["random"]
            known = sum(ends.values()) - ends["unknown"]
            if known:
                pairs.append((candle, Fraction(points, risk) - Fraction(total, known * risk)))
    net = trades_of_run["net"]
    against = net["against_random"]
    assert against["pairs"] == len(pairs)
    close_to(against["difference_r"], trade_reference.mean([value for _, value in pairs]))
    for shown, name, rows_of, label in (
        (net, "mean", values, "setup-mean"),
        (against, "difference", pairs, "setup-minus-random"),
    ):
        low, high, count = trade_reference.studentized_interval(rows_of, identity, label, weeks)
        assert shown["weeks" if weeks else "days"] == count
        for edge, value in (("low", low), ("high", high)):
            close_to(shown[f"{name}_ci_{edge}_r"], value)
        few = "insufficient_weeks" if weeks else "insufficient_days"
        assert shown[f"{name}_ci_reason"] == (None if low is not None else few)
    return entered


PLANS = [
    {"id": READY[0], "parameters": {}},
    {"id": READY[1], "parameters": {"multiple": 2}},
    {"id": READY[2], "parameters": {}},
    {"id": HOLD.id, "parameters": {"more": 60}},
]


@pytest.mark.parametrize(
    "name, setup, side",
    [
        *(("euro", setup, side) for setup in (FVG, SWEEP) for side in ("long", "short")),
        ("japan", FVG, "long"),
        ("japan", SWEEP, "short"),
    ],
)
def test_every_trade_agrees_with_a_literal_recount(
    request, tmp_path, monkeypatch, name, setup, side
):
    place = request.getfixturevalue(name)
    offer(monkeypatch, HOLD)
    zone, entry = (3600, 300) if name == "euro" else (900, 300)
    seen = Counter()
    trades(place.root, tmp_path / "plain", asked(place, zone, entry, setup, side))
    events_file = (tmp_path / "plain" / "events.jsonl").read_bytes()
    for number, plan in enumerate(PLANS):
        req = asked(place, zone, entry, setup, side, plan)
        detail, evidence = trades(place.root, tmp_path / str(number), req)
        assert (tmp_path / str(number) / "events.jsonl").read_bytes() == events_file
        events = lines(tmp_path / str(number))
        rows = expected(place, req, detail, events, plan)
        assert [told(line) for line in evidence] == [line for _, line in rows]
        weeks = plan["id"] == HOLD.id
        pip = 10
        identity = named(
            "hypothesis-comparison",
            COMPARED,
            place.profile.instrument.id,
            entry,
            place.period.start_us,
            place.period.end_us,
        )
        for _, line in compare_numbers(detail["trades"], rows, pip, weeks, identity):
            seen[plan["id"]] += 1
            seen[line["net"][0]] += 1
            seen["nights"] += line["nights"] > 0
        seen.update(line["reason"] for _, line in rows if line["reason"])
    assert all(seen[plan["id"]] for plan in PLANS)


LATE = TimeRange(us(2025, 1, 12, 22), us(2025, 2, 7, 22))


@pytest.fixture(scope="module")
def slow(tmp_path_factory):
    """One to five minutes without a price, again and again, often from the start of a candle."""
    rng, gone, at = Random(5), set(), LATE.start_us
    while (at := at + rng.randrange(18, 50) * MIN) < LATE.end_us:
        length = rng.randrange(1, 6)
        first = at // (5 * MIN) * 5 * MIN if length > 3 else at
        gone |= set(range(first, first + length * MIN, MIN))
    data = with_spread(export(LATE, 3, gone))
    return world(tmp_path_factory.mktemp("slow"), EURUSD, [data], LATE)


class Patient(trade_reference.Market):
    """Takes a price after the deadline too."""

    def entry(self, decision, bars, step):
        return super().entry(decision, bars + 10, step)


@pytest.mark.parametrize(
    "zone, entry, bars, minutes_late",
    [
        # From the deadline to the first price, in minutes; an entry waits for five at most.
        (300, 60, 1, {-1, 0, 1}),
        (300, 60, 3, {-1, 0, 1}),
        (900, 300, 1, {-1, 0}),
    ],
)
def test_no_trade_begins_after_its_deadline(tmp_path, slow, zone, entry, bars, minutes_late):
    """The same for an entry of the setup and for a random one, which gives way to another."""
    book, seen = slow.book, set()
    patient = replace(slow, book=Patient(book.quotes, book.sessions, book.status, book.end))
    for setup, side in ((FVG, "short"), (SWEEP, "long")):
        rules = {**RULES[setup], "target_bars": bars}
        req = asked(slow, zone, entry, setup, side, PLANS[1], parameters=rules)
        detail, evidence = trades(slow.root, tmp_path / setup, req)
        events = lines(tmp_path / setup)
        rows = [line for _, line in expected(slow, req, detail, events, PLANS[1])]
        assert [told(line) for line in evidence] == rows
        others = [line for _, line in expected(patient, req, detail, events, PLANS[1])]
        replaced = 0
        for line, other in zip(rows, others, strict=True):
            if "entry_us" in other:
                limit = book.deadline(line["decision_us"], bars, entry * 1_000_000)
                seen.add((other["entry_us"] - limit) // MIN)
                assert ("entry_us" in line) == (other["entry_us"] < limit)
            if line["reason"] is None:
                assert line["entry_us"] <= min(line["gross"][1], line["net"][1])
                replaced += line["random"] != other["random"]
        assert replaced
    assert minutes_late <= seen
