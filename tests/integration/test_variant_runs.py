"""Two saved runs compared, against a plain recount from their files; refusals and damage."""

from collections import Counter
from dataclasses import dataclass, replace
from decimal import Decimal
from fractions import Fraction
import gzip
import hashlib
import json
import shutil
from typing import ClassVar

from fastapi.testclient import TestClient
import pytest

from liqva import (
    fx_study,
    hypothesis_history as history,
    hypothesis_run,
    hypothesis_trials,
    hypothesis_variants,
)
from liqva.api import ORIGIN, create_app
from liqva.domain.setups import SETUPS
from liqva.domain.setups.swing_sweep import LongSweepSpec
from liqva.domain.v2 import TimeRange
from liqva.hypothesis_run import PARAMETERS, HypothesisRequest
from liqva.hypothesis_years import compute_any
from liqva.services.hypothesis_jobs import HypothesisJobs
from liqva.storage import Store, StorageError
from liqva.study_worker import encoded
from tests.integration.long_market import END, FVG, SWEEP, export, missing, store
from tests.integration.saved_hypotheses import interval, planned_value, save, saved_value
from tests.integration.short_years import pin
from tests.integration.test_api import TOKEN, login
from tests.integration.trade_market import EURUSD, HOLD, READY, RULES, offer, with_spread
from tests.unit import variant_reference
from tests.unit.test_fx_m1 import us
from tests.unit.test_hypothesis_pooled import named
from tests.unit.test_trade_statistics import near

BASE = "/api/v2/research/hypotheses"
MULTIPLE = READY[1]
PROFILE = "same-hour-1000-possible-r-bootstrap-t-2000-p2.5-p97.5-min30-v2"
START = us(2024, 9, 29, 21)  # Enough days for an interval; the same gaps at the end.
YEARS = {2024: TimeRange(START, us(2025, 1, 1)), 2025: TimeRange(us(2025, 1, 1), END)}


@dataclass(frozen=True)
class CloseSpec(LongSweepSpec):
    """A setup that only tests have: a level is taken only by a close beyond it."""

    version: str = "close-beyond-test-v1"
    same_candle: ClassVar = frozenset()

    def advance(self, candidate, bar):
        if candidate.phase == "await_sweep":
            level = candidate.origin.price
            if not (bar.close < level if self.direction == "long" else bar.close > level):
                return None, ""
        return super().advance(candidate, bar)


def market():
    return export(TimeRange(START, END), 5, missing())


def declare(monkeypatch):
    """One setup and one plan more, in the registries only."""
    offer(monkeypatch, HOLD)
    setup = replace(SETUPS[SWEEP], spec=CloseSpec, name="Закриття за рівнем")
    monkeypatch.setitem(SETUPS, setup.id, setup)
    for (key, zone, entry), model in list(PARAMETERS.items()):
        if key == SWEEP:
            monkeypatch.setitem(PARAMETERS, (setup.id, zone, entry), model)
    return setup.id


def shorten(monkeypatch):
    for module in (hypothesis_run, hypothesis_trials, hypothesis_variants):
        monkeypatch.setattr(module, "year_range", YEARS.__getitem__)
    monkeypatch.setattr(fx_study, "MIN_COVERAGE", 50)


def keep(owner, request, number):
    """A run of the real calculation, published as the service does it."""
    identifier = str(history.UUID(int=number))
    stage = owner.root / "hypotheses" / f".stage-{identifier}"
    stage.mkdir(parents=True)
    body = encoded(request.model_dump())
    history.put(stage / "request.json", body)
    history.put(stage / "source.json", b"{}")
    compute_any(owner.root / "fx-m1", request, stage)
    enter(owner, identifier, number)
    return identifier


def enter(owner, identifier, created_us):
    sha = history.publish(owner.root / "hypotheses" / f".stage-{identifier}", identifier)
    with owner.db() as db:
        db.execute("DELETE FROM hypothesis_runs WHERE id=?", (identifier,))
        db.execute("INSERT INTO hypothesis_runs VALUES(?,?,?)", (identifier, sha, created_us))


def body(root, setup=SWEEP, plan=2, **changes):
    chosen = {"id": MULTIPLE, "parameters": {"multiple": plan}} if type(plan) is int else plan
    parameters = {**RULES.get(setup, RULES[SWEEP]), **changes.pop("parameters", {})}
    return {
        **pin(root, EURUSD),
        "start_us": str(START),
        "end_us": str(END),
        "direction": "long",
        "zone_tf_s": 3600,
        "observation_tf_s": 300,
        "setup": setup,
        "parameters": parameters,
        "plan": chosen,
        **changes,
    }


HELD = {"id": HOLD.id, "parameters": {"more": 60}}
RUNS = {
    "base": {},
    "target": {"plan": 3},
    "wait": {"parameters": {"sweep_bars": 3}},
    "entry": {"observation_tf_s": 900},
    "other setup": {"setup": FVG},
    "held": {"plan": HELD},
    "years": {"years": [2024, 2025]},
    "years target": {"years": [2024, 2025], "plan": 3},
    "years held": {"years": [2024, 2025], "plan": HELD},
    "test setup": {"setup": "close-beyond-test-v1", "plan": HELD},
    "layers": {"context": [{"timeframe_s": 14_400, "condition": "trend", "bars": 3}]},
}


@pytest.fixture(scope="module")
def saved(tmp_path_factory):
    tmp = tmp_path_factory.mktemp("variants")
    root = store(tmp / "owner", with_spread(market()))
    owner = Store(tmp / "owner")
    with pytest.MonkeyPatch.context() as patch:
        declare(patch)
        shorten(patch)
        jobs = HypothesisJobs(owner)
        try:
            runs = {}
            for number, (name, changes) in enumerate(RUNS.items(), 1):
                request = HypothesisRequest.model_validate(body(root, **changes))
                runs[name] = keep(owner, request, number)
        finally:
            jobs.close()
            owner.close()
    return tmp / "owner", runs


@pytest.fixture
def scene(saved, monkeypatch):
    """The registries have nothing of the tests: a comparison needs only what was saved."""
    shorten(monkeypatch)
    owner = Store(saved[0])
    jobs = HypothesisJobs(owner)
    try:
        yield jobs, saved[1]
    finally:
        jobs.close()
        owner.close()


@pytest.fixture
def copied(saved, tmp_path, monkeypatch):
    shorten(monkeypatch)
    shutil.copytree(saved[0], tmp_path / "owner")
    owner = Store(tmp_path / "owner")
    jobs = HypothesisJobs(owner)
    try:
        yield jobs, saved[1]
    finally:
        jobs.close()
        owner.close()


# ---- a recount with nothing of the application but the files


def told_lines(path):
    raw = path.read_bytes()
    raw = gzip.decompress(raw) if path.suffix == ".gz" else raw
    return [json.loads(line) for line in raw.splitlines()]


def recount(directory):
    """The trades of a run by its files: year -> list, or None -> list for one period."""
    result = json.loads((directory / "result.json").read_bytes())
    long = result["request"]["direction"] == "long"
    evidence = {
        (row["candidate"], row["decision_us"]): row
        for row in told_lines(directory / "trades.jsonl.gz")
    }
    found = {}
    for file in sorted(directory.glob("events*")):
        year = file.name[7:11] if file.name != "events.jsonl" else None
        zones, trades = {}, found.setdefault(year, [])
        for event in told_lines(file):
            if event["zone"]:
                zones[event["candidate"]] = event["zone"]
            if event["state"] not in ("tracking", "no_target"):
                continue
            row = evidence.pop((event["candidate"], event["decision_us"]))
            if row["reason"] is not None:
                continue
            stop = event.get("stop") or zones[event["candidate"]]["lower" if long else "upper"]
            risk, points = abs(int(row["price"]) - int(row["stop"])), row["net"]["points"]
            own = more = None
            if points is not None:
                own = Fraction(int(points), risk)
                ends = (
                    {k: int(n) for k, n in row["random"]["ends"].items()} if row["random"] else {}
                )
                if n := sum(ends.values()) - ends.get("unknown", 0):
                    more = own - Fraction(int(row["random"]["points"]), n * risk)
            key = event["decision_us"], Fraction(stop)
            at = int(event["event_time_us"])
            trades.append({"at": at, "key": key, "r": own, "more": more, "plan_stop": row["stop"]})
            trades[-1]["results"] = tuple(
                (row[side]["end"], row[side]["points"]) for side in ("gross", "net")
            )
    assert not evidence
    return found


def own_seed(root, run):
    result = json.loads((root / "hypotheses" / run / "result.json").read_bytes())
    parts = result.get("years") or [result["request"]]
    edges = [part[name] for part in parts for name in ("start_us", "end_us")]
    instrument = result["source"]["dataset"]["instrument_id"]
    return named("hypothesis-variants", PROFILE, instrument, *edges)


PAIRS = [
    ("base", "target"),
    ("base", "wait"),
    ("base", "entry"),
    ("base", "other setup"),
    ("base", "held"),
    ("held", "test setup"),
    ("years", "years target"),
    ("years", "years held"),
]
WEEKLY = ("entry", "held", "years held", "test setup")


@pytest.mark.parametrize("before, after", PAIRS)
def test_every_number_equals_a_recount_from_the_files(scene, before, after):
    jobs, runs = scene
    root = jobs.store.root
    answer = hypothesis_variants.comparison(jobs, runs[after], runs[before])
    assert answer["reason"] is None
    told = answer["comparison"]
    assert (told["was"]["id"], told["became"]["id"]) == (runs[before], runs[after])
    found = [recount(root / "hypotheses" / runs[name]) for name in (before, after)]
    was, became = ([trade for part in run.values() for trade in part] for run in found)
    assert min(sum(trade["r"] is not None for trade in run) for run in (was, became)) > 10
    same = [Counter((t["key"], t["plan_stop"], t["results"]) for t in run) for run in (was, became)]
    assert told["unchanged"] == (same[0] == same[1])
    unit = told["interval_unit"]
    # Two hundred candles of 15 minutes are longer than a day, and a held trade has no such limit.
    assert unit == ("weeks" if after in WEEKLY else "days")
    for name, value, label in (
        ("difference", "r", "variant-mean"),
        ("against_random", "more", "variant-minus-random"),
    ):
        whole, low, high, first, second = variant_reference.apart(
            was, became, value, own_seed(root, runs[before]), label, unit == "weeks"
        )
        shown = told[name]
        assert (low is None) == (unit == "weeks")
        near(shown["difference_r"], whole)
        near(shown["difference_ci_low_r"], low)
        near(shown["difference_ci_high_r"], high)
        assert (shown[f"was_{unit}"], shown[f"became_{unit}"]) == (first, second)
    groups = variant_reference.groups(was, became)
    common = told["groups"]["common"]
    assert common["trades"] == groups["common"][0]
    near(common["was_mean_r"], groups["common"][1])
    near(common["became_mean_r"], groups["common"][2])
    for name in ("removed", "added"):
        assert told["groups"][name]["trades"] == groups[name][0]
        near(told["groups"][name]["mean_r"], groups[name][1])
    for name, run in (("was", was), ("became", became)):
        near(told["sum_r"][name], sum(trade["r"] for trade in run if trade["r"] is not None))
        assert told[name]["result"] == jobs.read(told[name]["id"])["trades"]
    if "years" not in before:
        assert told["years"] is None
        return
    better = 0
    for row in told["years"]["rows"]:
        means = []
        for name, run in zip(("was", "became"), found):
            known = [t["r"] for t in run[str(row["year"])] if t["r"] is not None]
            assert row[name]["known"] == len(known) > 0
            means.append(sum(known) / len(known))
            near(row[name]["mean_r"], means[-1])
        near(row["difference_r"], means[1] - means[0])
        better += means[1] > means[0]
    assert (told["years"]["compared"], told["years"]["better"]) == (2, better)


def test_what_each_change_does_to_the_trades(scene):
    """A wait refuses entries, a target keeps them, and a stop of the plan does not hide one."""
    jobs, runs = scene

    def groups(after, before="base"):
        told = hypothesis_variants.comparison(jobs, runs[before], runs[after])["comparison"]
        return told["groups"]

    target, wait, held = groups("target"), groups("wait"), groups("held")
    assert target["common"]["trades"] > 5 * (target["removed"]["trades"] + 1)
    assert wait["removed"]["trades"] > 0
    assert wait["common"]["was_mean_r"] == wait["common"]["became_mean_r"]
    # The plan moves every stop, so only the level of the setup can show that the entry is the same.
    root = jobs.store.root / "hypotheses"
    stops = [
        {t["key"]: t["plan_stop"] for t in recount(root / runs[name])[None]}
        for name in ("base", "held")
    ]
    both = stops[0].keys() & stops[1].keys()
    assert both and all(stops[0][key] != stops[1][key] for key in both)
    assert held["common"]["trades"] > 0
    assert groups("entry")["added"]["trades"] > 0


def test_only_what_differs_is_named(scene):
    jobs, runs = scene

    def changed(before, after):
        told = hypothesis_variants.comparison(jobs, runs[before], runs[after])["comparison"]
        return {(x["field"], x["name"]): (x["was"], x["became"]) for x in told["changes"]}

    assert changed("base", "target") == {("plan_parameter", "multiple"): (2, 3)}
    assert changed("base", "wait") == {("parameter", "sweep_bars"): (24, 3)}
    assert changed("base", "held") == {
        ("plan", None): (MULTIPLE, HOLD.id),
        ("plan_parameter", "multiple"): (2, None),
        ("plan_parameter", "more"): (None, 60),
    }
    entry = changed("base", "entry")
    # A usual number of candles follows the timeframe, so it is told as it was used.
    assert entry == {
        ("observation_tf_s", None): (300, 900),
        ("parameter", "reclaim_bars"): (12, 4),
    }
    setups = changed("base", "other setup")
    assert setups["setup", None] == (SWEEP, FVG)
    assert setups["parameter", "sweep_bars"] == (24, None)
    assert ("parameter", "swing_left") not in setups


def test_the_answer_does_not_depend_on_the_order_and_changes_nothing(scene):
    jobs, runs = scene

    def files():
        with jobs.store.db() as db:
            rows = [tuple(r) for r in db.execute("SELECT * FROM hypothesis_runs ORDER BY id")]
        return rows, {
            path: path.read_bytes()
            for path in (jobs.store.root / "hypotheses").rglob("*")
            if path.is_file()
        }

    before, tried = files(), jobs.attempts.summary()
    one = encoded(hypothesis_variants.comparison(jobs, runs["base"], runs["wait"]))
    assert one == encoded(hypothesis_variants.comparison(jobs, runs["wait"], runs["base"]))
    assert one == encoded(hypothesis_variants.comparison(jobs, runs["base"], runs["wait"]))
    assert files() == before and jobs.attempts.summary() == tried
    told = json.loads(one)["comparison"]
    [row] = [row for row in tried["setups"] if row["setup"] == SWEEP]
    assert told["tried"] == [{"setup": SWEEP, "variants": row["variants"]}]
    other = hypothesis_variants.comparison(jobs, runs["base"], runs["other setup"])["comparison"]
    assert [row["setup"] for row in other["tried"]] == [SWEEP, FVG]


def test_http(saved, monkeypatch):
    shorten(monkeypatch)
    owner, runs = saved
    with TestClient(create_app(owner, [], TOKEN), base_url=ORIGIN) as http:
        path = f"{BASE}/history/{runs['base']}"
        assert http.get(path + "/comparable").status_code == 401
        login(http)
        found = http.get(path + "/comparable").json()["data"]
        assert found["reason"] is None
        # The same setup first, the newest first; a run of the same variant is not offered.
        names = {run: name for name, run in runs.items()}
        assert [names[row["id"]] for row in found["runs"]] == [
            "held",
            "entry",
            "wait",
            "target",
            "test setup",
            "other setup",
        ]
        shown = {row["id"]: row for row in http.get(BASE + "/history").json()["data"]["runs"]}
        assert all(row == shown[row["id"]] for row in found["runs"])
        told = http.get(f"{path}/comparison/{runs['wait']}").json()["data"]
        assert told["comparison"]["verdict"] in ("better", "worse", "no_difference", "not_enough")
        same = http.get(f"{path}/comparison/{runs['layers']}").json()["data"]
        assert same == {"reason": "same_variant", "comparison": None}
        absent = str(history.UUID(int=999))
        for wrong, status in (
            (f"{path}/comparison/{absent}", 404),
            (f"{BASE}/history/{absent}/comparable", 404),
            (f"{path}/comparison/x", 422),
            (f"{path}/comparable?x=1", 422),
            (f"{path}/comparison/{runs['wait']}?x=1", 422),
        ):
            assert http.get(wrong).status_code == status, wrong


# ---- refusals


@pytest.fixture
def empty(tmp_path):
    owner = Store(tmp_path / "owner")
    jobs = HypothesisJobs(owner)
    try:
        yield jobs
    finally:
        jobs.close()
        owner.close()


def test_every_refusal_has_its_reason(empty):
    owner, made = empty.store, iter(range(1, 100))
    around = interval("-1.0", "1.0")
    two, three = ({"id": MULTIPLE, "parameters": {"multiple": n}} for n in (2, 3))

    def run(value):
        number = next(made)
        return save(owner, value, number, number)

    def planned(plan=three, symbol="EURUSD", **changes):
        return run(planned_value(around, plan, **{"setup": SWEEP, "symbol": symbol, **changes}))

    base = planned(two)
    final = {
        "start_us": str(hypothesis_trials.FINAL.start_us),
        "end_us": str(hypothesis_trials.FINAL.end_us),
        "final_of": base,
    }
    layer = (14_400, "trend", 5, around)
    refused = {
        "final": planned(**final),
        "no_plan": run(saved_value(around, setup=SWEEP)),
        "other_instrument": planned(symbol="GBPUSD", series_id="s2_" + "1" * 64),
        "other_direction": planned(direction="short"),
        "other_period": planned(end_us="1767132000000000"),
        "other_data": planned(manifest_sha256="1" * 64),
        "same_variant": run(planned_value(around, two, [layer], setup=SWEEP)),
    }
    fits = {
        "target": planned(),
        "setup": planned(setup=FVG),
        "timeframe": planned(zone_tf_s=3600),
        # One whole year is the same period, whichever way it was asked for.
        "year": planned(years=[2025]),
    }
    others = {
        "other_period": [
            planned(years=[2024, 2025], start_us="1704067200000000"),
        ],
        "other_data": [
            planned(series_id="s2_" + "2" * 64),
            planned(revision_id="20000000-0000-4000-8000-000000000000"),
        ],
        "same_variant": [base, planned(two)],
    }
    for reason, run_ids in [*((k, [v]) for k, v in refused.items()), *others.items()]:
        for other in run_ids:
            for pair in ((base, other), (other, base)):
                answer = hypothesis_variants.comparison(empty, *pair)
                assert answer == {"reason": reason, "comparison": None}, reason
    listed = hypothesis_variants.comparable(empty, base)
    assert [row["id"] for row in listed["runs"]] == [
        fits["year"],
        fits["timeframe"],
        fits["target"],
        fits["setup"],
    ]
    for reason in ("final", "no_plan"):
        assert hypothesis_variants.comparable(empty, refused[reason]) == {
            "reason": reason,
            "runs": [],
        }
    # These runs name trades that their files do not have: nothing is told about them.
    with pytest.raises(StorageError):
        hypothesis_variants.comparison(empty, base, fits["target"])


# ---- damage


def changed(jobs, run, change):
    """A run published again with other evidence, all of its checksums right."""
    directory = jobs.store.root / "hypotheses" / run
    stage = directory.parent / f".stage-{run}"
    directory.rename(stage)
    (stage / history.MANIFEST).unlink()
    result = json.loads((stage / "result.json").read_bytes())
    lines = told_lines(stage / history.TRADES_FILE)
    change(lines, result)
    raw = b"".join(encoded(line) + b"\n" for line in lines)
    result["trades"]["evidence_sha256"] = hashlib.sha256(raw).hexdigest()
    (stage / history.TRADES_FILE).write_bytes(gzip.compress(raw, mtime=0))
    (stage / "result.json").write_bytes(encoded(result))
    with jobs.store.db() as db:
        [created] = db.execute(
            "SELECT created_us FROM hypothesis_runs WHERE id=?", (run,)
        ).fetchone()
    enter(jobs.store, run, created)


def trade(lines):
    return next(x for x in lines if x["reason"] is None and x["net"]["points"] is not None)


def one_point(lines, _):
    row = trade(lines)
    row["net"]["points"] = str(int(row["net"]["points"]) + 1)


def one_random(lines, _):
    row = next(x for x in lines if x["reason"] is None and x["random"])
    row["random"]["points"] = str(int(row["random"]["points"]) + 1)


def another_moment(lines, _):
    lines[0]["decision_us"] = str(int(lines[0]["decision_us"]) + 1)


def another_order(lines, _):
    lines[0], lines[1] = lines[1], lines[0]


def another_mean(_, result):
    net = result["trades"]["net"]
    net["mean_r"] = str(Decimal(net["mean_r"]) + Decimal("0.000000000001"))


def another_bound(_, result):
    result["trades"]["net"]["against_random"]["random_mean_r"] = "0.000000000001"


def another_year(_, result):
    result["years"][0]["trades"]["gross"]["known"] += 1


@pytest.mark.parametrize(
    "name, change",
    [
        ("target", one_point),
        ("target", one_random),
        ("target", another_moment),
        ("target", another_order),
        ("target", another_mean),
        ("target", another_bound),
        ("years target", one_point),
        ("years target", another_year),
    ],
)
def test_numbers_that_disagree_with_the_evidence_are_an_error(copied, name, change):
    jobs, runs = copied
    base = runs["years" if "years" in name else "base"]
    changed(jobs, runs[name], lambda lines, result: None)
    assert hypothesis_variants.comparison(jobs, base, runs[name])["comparison"]
    changed(jobs, runs[name], change)
    for pair in ((base, runs[name]), (runs[name], base)):
        with pytest.raises(StorageError, match="hypothesis_variants_mismatch"):
            hypothesis_variants.comparison(jobs, *pair)


def test_a_damaged_or_missing_file_is_the_usual_error(copied):
    jobs, runs = copied
    directory = jobs.store.root / "hypotheses" / runs["target"]
    for file in sorted(directory.iterdir()):
        kept = file.read_bytes()
        for damage in (kept[:-1] + bytes([kept[-1] ^ 1]), None):
            if damage is None:
                file.unlink()
            else:
                file.write_bytes(damage)
            for pair in ((runs["base"], runs["target"]), (runs["target"], runs["base"])):
                with pytest.raises(StorageError, match="study_unavailable"):
                    hypothesis_variants.comparison(jobs, *pair)
        with pytest.raises(StorageError, match="study_unavailable"):
            hypothesis_variants.comparable(jobs, runs["target"])
        file.write_bytes(kept)
    assert hypothesis_variants.comparison(jobs, runs["base"], runs["target"])["comparison"]


def test_without_a_spread_there_is_no_main_number(tmp_path, monkeypatch):
    shorten(monkeypatch)
    root = store(tmp_path / "owner", market())
    owner = Store(tmp_path / "owner")
    jobs = HypothesisJobs(owner)
    try:
        runs = [
            keep(owner, HypothesisRequest.model_validate(body(root, plan=multiple)), multiple)
            for multiple in (2, 3)
        ]
        told = hypothesis_variants.comparison(jobs, *runs)["comparison"]
    finally:
        jobs.close()
        owner.close()
    assert (told["reason"], told["verdict"], told["became_interval"]) == ("no_spread", None, None)
    assert told["difference"]["difference_r"] is None
    assert told["was"]["result"]["net"] is None and told["was"]["result"]["gross"]["mean_r"]
    assert told["groups"]["common"]["was_mean_r"] is not None
