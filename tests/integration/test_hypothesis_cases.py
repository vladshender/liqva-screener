"""The cases of saved runs against a plain recount of their files; pages, filters and damage."""

from collections import Counter
from datetime import datetime, timedelta, timezone
from fractions import Fraction
import gzip
import json
from pathlib import Path
import shutil

from fastapi.testclient import TestClient
import pytest

from liqva import fx_m1, fx_study, hypothesis_cases, hypothesis_history as history, hypothesis_run
from liqva.api import ORIGIN, create_app
from liqva.domain.v2 import TimeRange
from liqva.hypothesis_run import HypothesisRequest
from liqva.services.hypothesis_jobs import HypothesisJobs
from liqva.storage import Store, StorageError
from tests.integration.long_market import END, FVG, START, SWEEP, two_files
from tests.integration.short_years import pin
from tests.integration.test_api import TOKEN, login
from tests.integration.test_long_life import PATIENT, YEARS as TOGETHER
from tests.integration.test_session_runs import LONDON, SESSION, declare
from tests.integration.test_trades import PLANS
from tests.integration.test_variant_runs import keep
from tests.integration.trade_market import AUTUMN, EASY, EURUSD, HOLD, RULES, USDJPY, offer
from tests.integration.trade_market import autumn, with_spread
from tests.unit.test_fx_m1 import us, write

BASE = "/api/v2/research/hypotheses"
OLD = "fvg-retest-rejection-swing-v1", "swing-sweep-reclaim-v1"
WAITING_ENDS = ("reached", "invalidated", "ambiguous", "expired", "no_target", "market_closed")
ENDED = {*WAITING_ENDS, "unknown", "censored", "merged"}
TREND = {"context": [{"timeframe_s": 14_400, "condition": "trend", "bars": 3}]}
DOUBLE = PLANS[1]
# Two years meet; two trading days are between the first and the last one, so a level may wait
# through them and be known to both.
YEARS = {**TOGETHER, 2023: TimeRange(us(2024, 12, 9), us(2024, 12, 27, 22))}
# A shared entry of 08:35 was taken by a level that formed before this morning began.
MORNING = us(2025, 1, 13, 7)
CUTS = {
    "early": YEARS,
    "early years": {**YEARS, 2025: TimeRange(MORNING, END)},
    "early neighbours": {
        2024: TimeRange(us(2025, 1, 12, 22), MORNING),
        2025: TimeRange(MORNING, END),
    },
}


def joined(*years, cut=YEARS):
    first, last = cut[years[0]].start_us, cut[years[-1]].end_us
    return {"start_us": str(first), "end_us": str(last), "years": list(years)}


def asked_runs(near):
    """Every setup with every plan and without one, and each kind of condition and period."""
    runs = {}
    for setup, side in ((FVG, "long"), (SWEEP, "short"), (SESSION, "short")):
        level = {"level_hours": LONDON} if setup == SESSION else {}
        rules = {"setup": setup, "direction": side, **level}
        for plan in (None, *PLANS):
            name = "no plan" if plan is None else plan["id"]
            runs[f"{setup} {name}"] = {**rules, "plan": plan}
        runs[f"{setup} years"] = {**rules, **joined(2024, 2025), "plan": DOUBLE}
    for setup in OLD:
        rules = {"setup": setup, "parameters": {**EASY}, "plan": None}  # They have no plans.
        runs[f"{setup} no plan"] = rules
        runs[f"{setup} years"] = {**rules, **joined(2024, 2025)}
    for name, cut in CUTS.items():
        period = joined(2024, 2025, cut=cut)
        if name == "early":
            period = {"start_us": str(MORNING), "end_us": str(END)}
        fast = {"setup": OLD[1], "parameters": EASY, "plan": None, "zone_tf_s": 300}
        runs[name] = {**fast, **period}
    patient = {"setup": SWEEP, "direction": "short", "parameters": PATIENT[SWEEP]}
    return {
        **runs,
        "patient": {**patient, **joined(2024, 2025)},
        "patient no plan": {**patient, **joined(2024, 2025), "plan": None},
        "apart": {**patient, **joined(2023, 2025), "direction": "long"},
        "hours": {"hours": {"city": "london", "start": "08:00", "end": "11:00"}},
        "layers": TREND,
        "layers no plan": {**TREND, "plan": None},
        "required": {**TREND, "context_required": True},
        # Only the registries of this test know this setup and this plan.
        "test only": {"setup": near, "level_hours": LONDON, "plan": PLANS[3]},
    }


@pytest.fixture(scope="module")
def saved(tmp_path_factory):
    tmp = tmp_path_factory.mktemp("cases")
    owner = Store(tmp / "owner")
    HypothesisJobs(owner).close()  # Its tables.
    root, runs = owner.root / "fx-m1", {}
    for number, data in enumerate(with_spread(data) for data in two_files()):
        fx_m1.ingest(root, write(tmp, f"{number}.csv", data), EURUSD)
    # The same prices without a spread, over the change of the clocks: every last cell is zero.
    header, *rows = autumn().split(b"\r\n")
    plain = [row.rpartition(b"\t")[0] + b"\t0" if row else row for row in rows]
    fx_m1.ingest(root, write(tmp, "yen.csv", b"\r\n".join([header, *plain])), USDJPY)
    with pytest.MonkeyPatch.context() as patch:
        offer(patch, HOLD)
        near = declare(patch)
        patch.setattr(hypothesis_run, "year_range", YEARS.__getitem__)
        patch.setattr(fx_study, "MIN_COVERAGE", 50)  # The first versions need whole candles.
        body = {
            "direction": "long",
            "zone_tf_s": 3600,
            "observation_tf_s": 300,
            "setup": SWEEP,
            "plan": DOUBLE,
        }
        period = {"start_us": str(START), "end_us": str(END)}
        yen = {"start_us": str(AUTUMN.start_us), "end_us": str(AUTUMN.end_us)}
        found = {name: (EURUSD, {**period, **more}) for name, more in asked_runs(near).items()}
        found["yen"] = USDJPY, yen
        for number, (name, (profile, more)) in enumerate(found.items(), 1):
            values = {**pin(root, profile), **body, **more}
            values.setdefault("parameters", RULES.get(values["setup"], EASY))
            patch.setattr(hypothesis_run, "year_range", CUTS.get(name, YEARS).__getitem__)
            runs[name] = keep(owner, HypothesisRequest.model_validate(values), number)
        owner.close()
    return owner.root, runs


@pytest.fixture
def scene(saved):
    """The registries have nothing of the tests any more: only what was saved is needed."""
    owner = Store(saved[0])
    jobs = HypothesisJobs(owner)
    try:
        yield jobs, saved[1]
    finally:
        jobs.close()
        owner.close()


NAMES = [*asked_runs("near"), "yen"]


def everything(jobs, run, **wanted):
    """All pages of one filter, one after another."""
    rows, answer = [], hypothesis_cases.page(jobs, run, **wanted)
    while True:
        assert answer["offset"] == len(rows)
        rows += answer["rows"]
        if answer["next_cursor"] is None:
            assert len(rows) == answer["total"]
            return rows
        assert len(answer["rows"]) == wanted.get("limit", 50)
        answer = hypothesis_cases.page(jobs, run, cursor=answer["next_cursor"], **wanted)


def listed(jobs, run):
    groups = hypothesis_cases.page(jobs, run)["groups"]
    return {group: everything(jobs, run, group=group) for group in groups}


# ---- a recount with nothing of the application but the files


def lines(path):
    raw = path.read_bytes()
    raw = gzip.decompress(raw) if path.suffix == ".gz" else raw
    return [json.loads(line) for line in raw.splitlines()]


def clock(moment):
    """The server in Athens: three hours ahead in summer, two after the last Sunday of October."""
    ahead = 3 if int(moment) < us(2024, 10, 27, 1) else 2
    wall = datetime(1970, 1, 1) + timedelta(microseconds=int(moment), hours=ahead)
    return f"{wall:%Y-%m-%dT%H:%M:%S}"


def recount(directory):
    """The plain facts of every case as the files tell them, in no order."""
    result = json.loads((directory / "result.json").read_bytes())
    request, long = result["request"], result["request"]["direction"] == "long"
    digits = json.loads(result["source"]["dataset"]["identity_json"])["digits"]
    planned = "plan" in request
    entered = ("tracking", "no_target") if planned else ("tracking",)
    trades, known = {}, {}
    if planned:
        for line in lines(directory / "trades.jsonl.gz"):
            trades[line["candidate"], line["decision_us"]] = line
    if "context" in request:
        for line in lines(directory / "context.jsonl.gz"):
            known[line["candidate"], line["decision_us"]] = line
    spread = planned and result["trades"]["net"] is not None

    def number(points):
        return None if points is None else Fraction(int(points), 10**digits)

    journals = []
    for file in sorted(directory.glob("events*")):
        cases = {}
        for event in lines(file):
            cases.setdefault(event["candidate"], []).append(event)
        journals.append((file.name[7:11], cases))
    met = Counter(key for _, cases in journals for key in cases)
    found = []
    for place, (year, cases) in enumerate(journals):
        for key, path in cases.items():
            last, first = path[-1], path[0]
            still = last["state"] not in ENDED
            # A December level waits in January, and is told there; only of neighbouring years.
            if (
                still
                and last["state"] != "tracking"
                and place + 1 < len(journals)
                and int(journals[place + 1][0]) == int(year) + 1
                and key in journals[place + 1][1]
            ):
                met[key] -= 1
                continue
            row = {"candidate": key, "year_file": year}
            entry = next((event for event in path if event["state"] in entered), None)
            row["level"] = first["level"]["price"] if first.get("level") else None
            row["zone"] = first["zone"] and (first["zone"]["lower"], first["zone"]["upper"])
            end = "censored" if still else last["state"]
            if entry is None:
                step = last["state"] if still else path[-2]["state"]
                row |= {"group": "no_entry", "step": step, "reason": end}
                row |= {"at": first["decision_us"], "entry": None, "r": None}
                row["states"] = [event["state"] for event in path]
                found.append(row)
                continue
            line = trades.pop((key, entry["decision_us"]), None)
            row["step"] = None
            seen = known.pop((key, entry["decision_us"]), None)
            row["layers"] = seen and [layer["state"] for layer in seen["layers"]]
            if line is None:
                stop = entry.get("stop") or first["zone"]["lower" if long else "upper"]
                numbers = entry["inputs"][0]["prices"]["close"], stop, entry["target"]["price"]
                row |= {"group": "entered", "reason": end, "at": entry["decision_us"], "r": None}
                row["entry"] = tuple(Fraction(price) for price in numbers)
                row["states"] = [event["state"] for event in path]
                found.append(row)
                continue
            row["at"] = line.get("entry_us") or entry["decision_us"]
            row["entry"] = tuple(number(line.get(name)) for name in ("price", "stop", "target"))
            row["states"] = [event["state"] for event in path[: path.index(entry)]]
            if line["reason"] is not None:
                row |= {"group": "no_trade", "reason": line["reason"], "r": None}
            else:
                side = line["net" if spread else "gross"]
                risk = abs(int(line["price"]) - int(line["stop"]))
                r = None if side["points"] is None else Fraction(int(side["points"]), risk)
                row |= {"group": "trade", "reason": side["end"], "r": r}
                row |= {"exit": side["minute_us"], "nights": int(line["nights"])}
                row |= {"exit_price": number(side["price"]), "doubtful": side["doubtful"]}
            found.append(row)
    assert not trades and not known
    for row in found:
        row["repeated"] = met[row["candidate"]] > 1
    return result, found


def agree(told, plain):
    """One shown row against the plain facts."""
    for name in ("candidate", "group", "step", "reason", "level", "repeated"):
        assert told[name] == plain[name], name
    assert (told["zone"] and (told["zone"]["lower"], told["zone"]["upper"])) == plain["zone"]
    assert told["at"] == {"us": plain["at"], "server": clock(plain["at"])}
    assert [step["state"] for step in told["steps"]] == plain["states"]
    entry = told["entry"]
    if plain["entry"] is None:
        assert entry is None
    else:
        prices = (entry[name] for name in ("price", "stop", "target"))
        assert tuple(price and Fraction(price) for price in prices) == plain["entry"]
    if plain["group"] != "trade":
        assert told["trade"] is None
        return
    side = told["trade"]["net"] or told["trade"]["gross"]
    assert side["at"]["us"] == plain["exit"] and side["at"]["server"] == clock(plain["exit"])
    assert (side["price"] and Fraction(side["price"])) == plain["exit_price"]
    assert (side["doubtful"], told["trade"]["nights"]) == (plain["doubtful"], plain["nights"])
    if plain["r"] is None:
        assert side["r"] is None
    else:
        assert abs(Fraction(side["r"]) - plain["r"]) < Fraction(1, 10**11)


@pytest.mark.parametrize("name", NAMES)
def test_every_row_and_sum_agrees_with_the_files_and_the_result(scene, name):
    jobs, runs = scene
    result, plain = recount(jobs.store.root / "hypotheses" / runs[name])
    groups = listed(jobs, runs[name])
    rows = [row for group in groups.values() for row in group]
    # Every case once, in the order of time inside its group.
    assert len(plain) == len(rows) == result["summary"]["candidates"]
    left = {}
    for row in plain:
        left.setdefault((row["candidate"], row["at"], row["reason"]), []).append(row)
    for row in rows:
        agree(row, left[row["candidate"], row["at"]["us"], row["reason"]].pop())
        assert row.get("layers") is None or len(row["layers"]) == len(result["request"]["context"])
    for group in groups.values():
        assert group == sorted(group, key=lambda row: int(row["at"]["us"]))
    # The numbers of the filter are those of the result.
    answer = hypothesis_cases.page(jobs, runs[name])
    total = Counter()
    for count in answer["counts"]:
        assert count["cases"] > 0
        total[count["group"], count["reason"]] += count["cases"]
    assert sum(total.values()) == len(rows)
    summary = result["summary"]
    if "trades" not in result:
        assert answer["groups"] == ["entered", "no_entry"] and answer["after_spread"] is None
        assert len(groups["entered"]) == summary["reached_state"]["tracking"]
        ends = Counter()
        for (_, reason), cases in total.items():
            ends[reason] += cases
        assert ends == +Counter(summary["terminal"])
        return
    told = result["trades"]
    side = told["net"] or told["gross"]
    assert answer["groups"] == ["trade", "no_trade", "no_entry"]
    assert answer["after_spread"] == (told["net"] is not None)
    assert {end: total["trade", end] for end in side["ends"]} == side["ends"]
    refused = {reason: cases for (group, reason), cases in total.items() if group == "no_trade"}
    assert refused == +Counter(told["no_trade"])
    assert len(groups["trade"]) + len(groups["no_trade"]) == told["entries"]
    way = "net" if told["net"] else "gross"
    results = [
        Fraction(row["trade"][way]["r"]) for row in groups["trade"] if row["trade"][way]["r"]
    ]
    assert len(results) == side["known"] > 0
    assert abs(sum(results) / len(results) - Fraction(side["mean_r"])) < Fraction(1, 10**10)


def test_the_scene_has_what_it_should_check(scene):
    """The market gives every group, several ends and reasons, and trades that the plan stopped."""
    jobs, runs = scene
    ends, reasons, against = set(), set(), 0
    for name in NAMES:
        _, plain = recount(jobs.store.root / "hypotheses" / runs[name])
        ends |= {row["reason"] for row in plain if row["group"] == "trade"}
        reasons |= {row["reason"] for row in plain if row["group"] == "no_trade"}
        # The setup reached its own target later, but the trade had ended at its stop.
        reached = set()
        for file in (jobs.store.root / "hypotheses" / runs[name]).glob("events*"):
            reached |= {e["candidate"] for e in lines(file) if e["state"] == "reached"}
        stopped = {r["candidate"] for r in plain if (r["group"], r["reason"]) == ("trade", "stop")}
        both = stopped & reached
        against += len(both)
        for row in everything(jobs, runs[name]) if both else ():
            if row["candidate"] in both:
                assert row["reason"] == "stop"
                assert not {"tracking", "reached"} & {step["state"] for step in row["steps"]}
    assert ends >= {"target", "stop", "market_closed"} and against > 0
    assert reasons >= {"outside_hours", "condition_not_met"}


def test_every_filter_gives_exactly_its_count(scene):
    jobs, runs = scene
    for name in ("patient", "apart", "patient no plan", "hours"):
        run = runs[name]
        answer = hypothesis_cases.page(jobs, run)
        whole = listed(jobs, run)
        for count in answer["counts"]:
            wanted = {key: count[key] for key in ("group", "step", "reason", "year")}
            rows = everything(jobs, run, limit=7, **wanted)
            assert len(rows) == count["cases"]
            assert rows == [
                row
                for row in whole[count["group"]]
                if (row["step"], row["reason"]) == (count["step"], count["reason"])
                and datetime.fromtimestamp((int(row["at"]["us"]) - 1) / 1e6, timezone.utc).year
                == count["year"]
            ]
        # A part of a filter is the sum of its counts.
        for year in {count["year"] for count in answer["counts"]}:
            for group in answer["groups"]:
                cases = [
                    count["cases"]
                    for count in answer["counts"]
                    if (count["group"], count["year"]) == (group, year)
                ]
                page = hypothesis_cases.page(jobs, run, group=group, year=year)
                assert page["total"] == sum(cases)


def by_result(plain, order):
    """The recounted trades from one end: by the exact fraction, then by time, the unknown last."""
    sign = 1 if order == "worst" else -1
    trades = [row for row in plain if row["group"] == "trade"]
    known = [row for row in trades if row["r"] is not None]
    known.sort(key=lambda row: (sign * row["r"], int(row["at"])))
    unknown = [row for row in trades if row["r"] is None]
    return known + sorted(unknown, key=lambda row: int(row["at"]))


@pytest.mark.parametrize("order", ["worst", "best"])
def test_an_order_by_result_has_the_same_trades_from_the_other_end(scene, order):
    jobs, runs = scene
    equal = 0
    for name in ("patient", "apart", "hours", "yen", "test only"):
        run = runs[name]
        _, plain = recount(jobs.store.root / "hypotheses" / run)
        dated = everything(jobs, run, group="trade")
        rows = everything(jobs, run, group="trade", order=order, limit=7)
        wanted = by_result(plain, order)
        told = [(int(row["at"]["us"]), row["reason"]) for row in rows]
        assert told == [(int(row["at"]), row["reason"]) for row in wanted], name
        equal += len(wanted) - len({row["r"] for row in wanted})

        def whole(found):
            return Counter(json.dumps(row, sort_keys=True) for row in found)

        assert whole(rows) == whole(dated)
        # A filter leaves the order as it was.
        for count in hypothesis_cases.page(jobs, run)["counts"]:
            if count["group"] == "trade":
                part = {"reason": count["reason"], "year": count["year"]}
                found = everything(jobs, run, group="trade", order=order, limit=3, **part)
                left = [row for row in rows if row in found]
                assert found == left and len(found) == count["cases"]
    assert equal > 0


def test_equal_and_unknown_results_have_their_place():
    """One third is not 0.333333333333, and an unknown end is last from both ends."""
    results = [
        None,
        Fraction(1, 3),
        Fraction(-1),
        None,
        Fraction(333333333333, 10**12),
        Fraction(-1),
    ]
    kind = hypothesis_cases.Kind("trade", None, "time")
    rows = [hypothesis_cases.Case(kind, 2024, n, b"", r) for n, r in enumerate(results)]
    for order, places in (("worst", [2, 5, 4, 1, 0, 3]), ("best", [1, 4, 2, 5, 0, 3])):
        assert [row.time_us for row in hypothesis_cases._by_result(rows, order)] == places


def test_a_case_over_the_new_year_is_one_row(scene):
    jobs, runs = scene
    result, plain = recount(jobs.store.root / "hypotheses" / runs["patient"])
    assert result["handed_over"] > 0 and not any(row["repeated"] for row in plain)
    rows = [row for group in listed(jobs, runs["patient"]).values() for row in group]
    assert len({row["candidate"] for row in rows}) == len(rows)
    # It formed in December, entered in January and belongs to the year of the entry.
    crossed = [
        row
        for row in rows
        if row["entry"] and row["steps"][0]["known"]["server"] < "2025" < row["at"]["server"]
    ]
    assert crossed
    answer = everything(jobs, runs["patient"], group=crossed[0]["group"], year=2025)
    assert crossed[0]["candidate"] in {row["candidate"] for row in answer}


def test_a_case_of_years_that_do_not_meet_is_marked_in_both(scene):
    """The result counts it in both, so the list has both and says so."""
    jobs, runs = scene
    rows = [row for group in listed(jobs, runs["apart"]).values() for row in group]
    times = Counter(row["candidate"] for row in rows)
    assert max(times.values()) == 2 and jobs.read(runs["apart"])["handed_over"] == 0
    assert all(row["repeated"] == (times[row["candidate"]] == 2) for row in rows)


def test_the_very_end_of_a_year_belongs_to_it():
    edge = us(2025, 1, 1)
    assert [hypothesis_cases.year_of(edge + more) for more in (-1, 0, 1)] == [2024, 2024, 2025]


def test_the_clock_of_the_server_in_summer_and_winter(scene):
    jobs, runs = scene
    rows = [row for group in listed(jobs, runs["yen"]).values() for row in group]
    ahead = set()
    for row in rows:
        utc = datetime(1970, 1, 1) + timedelta(microseconds=int(row["at"]["us"]))
        ahead.add(
            (datetime.fromisoformat(row["at"]["server"]) - utc, utc >= datetime(2024, 10, 27))
        )
    assert ahead == {(timedelta(hours=3), False), (timedelta(hours=2), True)}
    # A file without a spread: results before costs, and no spread instead of a zero.
    trades = everything(jobs, runs["yen"])
    assert trades and all(row["trade"]["net"] is None for row in trades)
    assert all(row["entry"]["spread_pips"] is None for row in trades)
    entry = trades[0]["entry"]  # A pip of a yen pair is a hundredth.
    distance = abs(Fraction(entry["price"]) - Fraction(entry["stop"])) * 100
    assert Fraction(entry["stop_pips"]) == distance


def test_details_of_a_trade(scene):
    jobs, runs = scene
    rows = everything(jobs, runs["layers"])
    root = jobs.store.root / "hypotheses" / runs["layers"]
    evidence = {line["candidate"]: line for line in lines(root / "trades.jsonl.gz")}
    seen = {line["candidate"]: line for line in lines(root / "context.jsonl.gz")}
    for row in rows:
        line, entry = evidence[row["candidate"]], row["entry"]
        assert Fraction(entry["spread_pips"]) == Fraction(int(line["spread"]), 10)
        distance = abs(Fraction(entry["price"]) - Fraction(entry["stop"])) * 10_000
        assert Fraction(entry["stop_pips"]) == distance
        for way in ("gross", "net"):
            assert row["trade"][way]["at"]["us"] == line[way]["minute_us"]
        [layer] = row["layers"]
        assert layer == {
            "timeframe_s": 14_400,
            "condition": "trend",
            "state": seen[row["candidate"]]["layers"][0]["state"],
        }
    for row in everything(jobs, runs[f"{SESSION} no plan"], group="entered"):
        assert (
            int(row["window"]["end"]["us"]) - int(row["window"]["start"]["us"]) == 8 * 3600 * 10**6
        )
        assert row["window"]["start"]["server"].endswith("T02:00:00")  # Midnight in London.


def test_a_merged_case_names_the_level_that_entered(scene):
    jobs, runs = scene
    merged = 0
    for name in NAMES:
        found = hypothesis_cases.page(jobs, runs[name])["counts"]
        if not any(count["reason"] == "merged" for count in found):
            continue
        rows = [row for group in listed(jobs, runs[name]).values() for row in group]
        places = {row["candidate"]: row for row in rows}
        events = [
            event
            for file in (jobs.store.root / "hypotheses" / runs[name]).glob("events*")
            for event in lines(file)
        ]
        for event in events:
            if event["state"] == "merged" and name not in CUTS:
                merged += 1
                winner = places[event["merged_into"]]
                told = places[event["candidate"]]["merged_into"]
                assert told == {"listed": True, "level": winner["level"], "zone": winner["zone"]}
    assert merged > 0


def lost_winners(jobs, run):
    """Rows of the shared entries whose winner is in no journal of the run."""
    files = (jobs.store.root / "hypotheses" / run).glob("events*")
    events = [event for file in files for event in lines(file)]
    known = {event["candidate"] for event in events}
    lost = {e["candidate"] for e in events if e["state"] == "merged"} & {
        e["candidate"] for e in events if e.get("merged_into", None) not in {None, *known}
    }
    rows = [row for group in listed(jobs, run).values() for row in group]
    return [row for row in rows if row["candidate"] in lost]


def test_a_winner_that_formed_before_the_period_is_said_to_be_unknown(scene):
    """The first versions tell only what formed inside a period, also inside each year."""
    jobs, runs = scene
    for name in ("early", "early years"):
        rows = lost_winners(jobs, runs[name])
        assert rows, name
        for row in rows:
            assert row["reason"] == "merged"
            assert row["merged_into"] == {"listed": False, "level": None, "zone": None}
    # The year before may still have it: then its level is known and told.
    root = jobs.store.root / "hypotheses" / runs["early neighbours"]
    old, new = (
        {e["candidate"]: e for e in lines(root / f"events-{y}.jsonl.gz")} for y in (2024, 2025)
    )
    found = [e for e in new.values() if e["state"] == "merged" and e["merged_into"] not in new]
    assert found and all(event["merged_into"] in old for event in found)
    assert lost_winners(jobs, runs["early neighbours"]) == []


def test_a_lost_winner_of_a_long_life_is_damage(scene, monkeypatch):
    """Such a journal has every case that waited, so a winner cannot be missing."""
    jobs, runs = scene
    value = jobs.read(runs[f"{SWEEP} no plan"])
    real = hypothesis_cases._Reader.periods

    def renamed(self):
        periods = real(self)
        event = next(
            c.last for p in periods for c in p.cases.values() if c.last["state"] == "merged"
        )
        event["merged_into"] = "hypothesis-level_" + "0" * 64
        return periods

    monkeypatch.setattr(hypothesis_cases._Reader, "periods", renamed)
    with pytest.raises(StorageError, match="study_unavailable"):
        hypothesis_cases.read(jobs.store.root, runs[f"{SWEEP} no plan"], value)


# ---- the service


def copy_of(saved, tmp_path):
    return shutil.copytree(
        saved[0], tmp_path / "owner", ignore=shutil.ignore_patterns("*.lock", "fx-m1")
    )


def bytes_of(root):
    # The database of the application opens its own files; the runs are what a reader may touch.
    return {
        path: path.read_bytes() for path in Path(root, "hypotheses").rglob("*") if path.is_file()
    }


def test_over_http(saved, tmp_path):
    root, runs = copy_of(saved, tmp_path), saved[1]
    before = bytes_of(root)
    with TestClient(create_app(root, [], TOKEN), base_url=ORIGIN) as http:
        assert http.get(f"{BASE}/history/{runs['patient']}/cases").status_code == 401
        login(http)
        counted = http.get(BASE + "/trials").json()["data"]

        def ask(name="patient", **params):
            answer = http.get(f"{BASE}/history/{runs[name]}/cases", params=params)
            body = answer.json()
            return answer.status_code, body["data"] if "data" in body else body["error"]["code"]

        status, first = ask(limit=2)
        assert (status, first["group"], first["offset"]) == (200, "trade", 0)
        cursor = first["next_cursor"]
        assert ask(limit=2, cursor=cursor)[1]["offset"] == 2
        # A cursor of another run, another filter, or one that nobody gave.
        assert ask("hours", cursor=cursor) == (400, "invalid_cursor")
        assert ask(group="no_entry", cursor=cursor) == (400, "invalid_cursor")
        reason = first["rows"][0]["reason"]
        assert ask(reason=reason, cursor=cursor) == (400, "invalid_cursor")
        assert ask(year=2025, cursor=cursor) == (400, "invalid_cursor")
        # Nor one of another order; an order by result is only of trades.
        worst = ask(limit=2, order="worst")[1]["next_cursor"]
        assert ask(limit=2, order="worst", cursor=worst)[1]["offset"] == 2
        assert ask(cursor=worst) == ask(order="best", cursor=worst) == (400, "invalid_cursor")
        assert ask(order="worst", cursor=cursor) == (400, "invalid_cursor")
        assert ask("patient no plan", order="worst")[0] == 422
        binding = cursor.rpartition(":")[0]
        for place in ("0", "-1", "02", "x", "", str(first["total"]), "99999999", "٢"):
            assert ask(cursor=f"{binding}:{place}") == (400, "invalid_cursor"), place
        for wrong in (
            {"group": "entered"},
            {"group": "other"},
            {"reason": "outside_hours"},
            {"step": "tracking"},
            {"year": 2019},
            {"limit": 51},
            {"limit": 0},
            {"sort": "r"},
            {"order": "time"},
            {"order": "worst", "group": "no_trade"},
            {"order": "best", "group": "no_entry"},
        ):
            assert ask(**wrong)[0] == 422, wrong
        missing = "00000000-0000-0000-0000-00000000ffff"
        assert http.get(f"{BASE}/history/{missing}/cases").status_code == 404
        # Looking is not an attempt, and writes nothing.
        assert http.get(BASE + "/trials").json()["data"] == counted
    assert bytes_of(root) == before


def test_a_damaged_file_has_no_list(saved, tmp_path):
    root, run = copy_of(saved, tmp_path), saved[1]["patient"]
    owner = Store(root)
    jobs = HypothesisJobs(owner)
    try:
        for file in ("events-2025.jsonl.gz", "trades.jsonl.gz", "result.json"):
            assert hypothesis_cases.page(jobs, run)["total"] > 0  # Also remembered.
            path = root / "hypotheses" / run / file
            whole = path.read_bytes()
            path.write_bytes(whole[:-9] + bytes([whole[-9] ^ 1]) + whole[-8:])
            with pytest.raises(StorageError, match="study_unavailable"):
                hypothesis_cases.page(jobs, run)
            path.write_bytes(whole)
    finally:
        jobs.close()
        owner.close()


@pytest.mark.parametrize(
    "where",
    [
        ("summary", "terminal", "expired"),
        ("summary", "censored_phase", "tracking"),
        ("summary", "candidates"),
        ("trades", "no_trade", None),
        ("trades", "net", "ends", "stop"),
        ("trades", "gross", "doubtful"),
        ("trades", "net", "known"),
        ("handed_over",),
    ],
)
def test_numbers_that_disagree_with_the_result_are_refused(scene, where):
    """The files are whole, but the result says something else: there is no list."""
    jobs, runs = scene
    value = json.loads(json.dumps(jobs.read(runs["patient"])))
    hypothesis_cases.read(jobs.store.root, runs["patient"], value)
    *path, last = where
    place = value
    for key in path:
        place = place[key]
    place[next(iter(place)) if last is None else last] += 1
    with pytest.raises(StorageError, match="study_unavailable"):
        hypothesis_cases.read(jobs.store.root, runs["patient"], value)


def test_another_mean_is_refused(scene):
    jobs, runs = scene
    for side in ("gross", "net"):
        value = json.loads(json.dumps(jobs.read(runs["patient"])))
        value["trades"][side]["mean_r"] = "0.123456789012"
        with pytest.raises(StorageError, match="study_unavailable"):
            hypothesis_cases.read(jobs.store.root, runs["patient"], value)


def test_the_list_knows_no_setup_plan_or_condition():
    """Everything of one setup or plan comes from the files and is told by its id."""
    from liqva.domain.conditions import CONDITIONS
    from liqva.domain.plans import PLANS as OFFERED
    from liqva.domain.setups import SETUPS

    text = Path(hypothesis_cases.__file__).read_text(encoding="utf-8")
    for name in (*SETUPS, *OFFERED, *CONDITIONS, "SETUPS", "PLANS", "CONDITIONS"):
        assert f'"{name}"' not in text and f"import {name}" not in text
    assert history.artifact_dir and "zone_info" in text
