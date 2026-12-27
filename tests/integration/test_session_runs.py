"""Whole runs of a level from hours: requests, trades, years, comparison, report and storage."""

from dataclasses import dataclass, replace
from decimal import Decimal
import gzip
import json
import shutil
from typing import ClassVar

from fastapi.testclient import TestClient
import pytest

from liqva import hypothesis_run, hypothesis_variants
from liqva.api import ORIGIN, create_app
from liqva.domain.setups import SETUPS
from liqva.domain.setups.base import MAX_WAIT, Parameter, Step
from liqva.domain.setups.long_life import BY_SOURCE, HoursLevel
from liqva.domain.v2 import TimeRange
from liqva.hypothesis_report import run_report
from liqva.hypothesis_run import HypothesisRequest
from liqva.services.hypothesis_jobs import HypothesisJobs
from liqva.storage import Store
from liqva.study_worker import encoded
from tests.integration.long_market import END, START, SWEEP, two_files
from tests.integration.short_years import pin
from tests.integration.test_api import TOKEN, login
from tests.integration.test_long_life import YEARS, lines
from tests.integration.test_trades import PLANS, asked, expected, told, world
from tests.integration.test_variant_runs import keep
from tests.integration.trade_market import EASY, EURUSD, HOLD, READY, RULES, offer, trades
from tests.integration.trade_market import with_spread
from tests.unit.test_fx_m1 import us

BASE = "/api/v2/research/hypotheses"
SESSION = "session-sweep-reclaim-v1"
LONDON = {"city": "london", "start": "00:00", "end": "08:00"}
DAYTIME = {"city": "london", "start": "08:00", "end": "16:00"}
TOKYO = {"city": "tokyo", "start": "09:00", "end": "17:00"}


@dataclass(frozen=True)
class NearSpec(HoursLevel):
    """A setup that only tests have: the price comes near the level and leaves it untouched."""

    away_bars: int = 24
    version: str = "session-near-test-v1"

    phases: ClassVar = {"await_near": BY_SOURCE, "await_away": "away_bars"}
    waits_through_close: ClassVar = frozenset({"await_near", "await_away"})
    stop_reason: ClassVar[str] = "close_beyond_level"

    def advance(self, candidate, bar):
        level, long = candidate.origin.price, self.direction == "long"
        apart = bar.low - level if long else level - bar.high
        if apart < 0:
            return "invalidated", "passed"
        if candidate.phase == "await_near":
            return ("await_away", "came_near") if apart <= Decimal("0.0006") else (None, "")
        if (bar.close - level if long else level - bar.close) >= Decimal("0.0007"):
            candidate.stop = level
            return "confirmed", "went_away"
        return None, ""


def declare(monkeypatch):
    """One module and one line of the registry: nothing else knows about the setup."""
    steps = (
        Step("await_near", "Рівень", "Чекаємо наближення"),
        Step("await_away", "Поруч", "Ціна біля рівня"),
        Step("confirmed", "Відхід", "Ціна відійшла"),
    )
    away = Parameter("away_bars", "Чекати відходу", MAX_WAIT, "Скільки свічок {entry} чекати")
    ready = SETUPS[SESSION]
    setup = replace(ready, spec=NearSpec, name="Біля рівня", steps=steps, parameters=(away,))
    monkeypatch.setitem(SETUPS, setup.id, setup)
    for key, model in hypothesis_run._all_parameters().items():
        if key[0] == setup.id:
            monkeypatch.setitem(hypothesis_run.PARAMETERS, key, model)
    monkeypatch.setitem(RULES, SESSION, EASY)
    monkeypatch.setitem(RULES, setup.id, EASY)
    return setup.id


@pytest.fixture(scope="module")
def euro(tmp_path_factory):
    files = [with_spread(data) for data in two_files()]
    return world(tmp_path_factory.mktemp("session"), EURUSD, files, TimeRange(START, END))


@pytest.mark.parametrize("side", ["long", "short"])
@pytest.mark.parametrize("name", ["session", "near"])
def test_every_trade_of_every_plan_agrees_with_a_recount(euro, tmp_path, monkeypatch, name, side):
    """Also for a setup with other steps that only this test declares."""
    offer(monkeypatch, HOLD)
    near = declare(monkeypatch)
    setup, level = (SESSION, TOKYO) if name == "session" else (near, LONDON)
    plain = asked(euro, 3600, 300, setup, side, level_hours=level)
    detail, _ = trades(euro.root, tmp_path / "plain", plain)
    events = lines(tmp_path / "plain")
    entered = 0
    for number, plan in enumerate(PLANS):
        req = asked(euro, 3600, 300, setup, side, plan, level_hours=level)
        found, evidence = trades(euro.root, tmp_path / str(number), req)
        assert lines(tmp_path / str(number)) == events
        rows = expected(euro, req, found, events, plan)
        assert [told(line) for line in evidence] == [line for _, line in rows]
        entered += sum(line["reason"] is None for _, line in rows)
        assert found["summary"]["level_windows"] == detail["summary"]["level_windows"]
    assert entered > 8
    formed = [e for e in events if e["previous"] is None]
    windows = detail["summary"]["level_windows"]
    assert windows["levels"] == len(formed) == detail["summary"]["candidates"]
    assert windows["total"] == windows["levels"] + sum(windows["without"].values())
    # The setup candles are not read: only a plan that needs them does it, for itself.
    assert [grid["timeframe_s"] for grid in detail["source"]["grids"]] == [300]


def test_both_kinds_of_hours_and_a_required_timeframe(euro, tmp_path, monkeypatch):
    """The hours of the level and the hours of an entry are two different things."""
    monkeypatch.setitem(RULES, SESSION, EASY)
    plan = {"id": READY[1], "parameters": {"multiple": 2}}
    entry = {"city": "new_york", "start": "08:00", "end": "12:00"}
    layer = {"context": [{"timeframe_s": 14_400, "condition": "trend", "bars": 3}]}

    def ran(name, **changes):
        req = asked(euro, 3600, 300, SESSION, "short", plan, level_hours=LONDON, **changes)
        return req, *trades(euro.root, tmp_path / name, req)

    _, whole, every = ran("whole")
    req, some, allowed = ran("hours", hours=entry)
    _, _, needed = ran("both", hours=entry, **layer, context_required=True)
    assert req.model_dump()["hours"] == entry and req.model_dump()["level_hours"] == LONDON
    # The levels do not depend on when an entry is allowed.
    assert some["summary"] == whole["summary"]
    events = [(tmp_path / name / "events.jsonl").read_bytes() for name in ("whole", "hours")]
    assert events[0] == events[1]
    by_key = {line["candidate"]: line for line in every}
    for line in allowed:
        hour = int(line["decision_us"]) // 3_600_000_000 % 24  # New York is UTC-5 in winter.
        assert (line["reason"] == "outside_hours") == (not 13 <= hour < 17)
        if line["reason"] is None:
            assert line["net"] == by_key[line["candidate"]]["net"]
    assert {line["reason"] for line in allowed} >= {None, "outside_hours"}
    assert {line["reason"] for line in needed} & {"condition_not_met", "condition_unknown"}


# ---- saved runs


@pytest.fixture(scope="module")
def saved(euro, tmp_path_factory):
    """Runs published as the service does it, on a market around the New Year."""
    owner = Store(tmp_path_factory.mktemp("saved") / "owner")
    shutil.copytree(euro.root, owner.root / "fx-m1")
    root, runs = owner.root / "fx-m1", {}
    HypothesisJobs(owner).close()
    plan = {"id": READY[1], "parameters": {"multiple": 2}}
    many = {
        "start_us": str(YEARS[2024].start_us),
        "end_us": str(YEARS[2025].end_us),
        "years": [2024, 2025],
    }
    both = {"level_hours": DAYTIME, **many}
    with pytest.MonkeyPatch.context() as patch:
        near = declare(patch)
        patch.setattr(hypothesis_run, "year_range", YEARS.__getitem__)
        for number, (name, changes) in enumerate(
            {
                "london": {"level_hours": LONDON},
                "tokyo": {"level_hours": TOKYO},
                "swing": {"setup": SWEEP},
                "near": {"setup": near, "level_hours": LONDON},
                "years": both,
                "2024": {**both, "end_us": str(YEARS[2024].end_us), "years": [2024]},
                "2025": {**both, "start_us": str(YEARS[2025].start_us), "years": [2025]},
                "no plan": {"level_hours": LONDON, "plan": None},
                # Hours without a single level: over the close of a week.
                "nothing": {
                    "level_hours": {"city": "london", "start": "21:00", "end": "23:00"},
                    "start_us": str(us(2025, 1, 16, 23)),
                    "observation_tf_s": 3600,
                },
            }.items(),
            1,
        ):
            values = {
                **pin(root, EURUSD),
                "start_us": str(START),
                "end_us": str(END),
                "direction": "short",
                "zone_tf_s": 3600,
                "observation_tf_s": 300,
                "setup": SESSION,
                "parameters": EASY,
                "plan": plan,
                **changes,
            }
            request = HypothesisRequest.model_validate(values)
            runs[name] = keep(owner, request, number)
    jobs = HypothesisJobs(owner)
    try:
        yield jobs, runs
    finally:
        jobs.close()
        owner.close()


def test_the_years_add_up_and_a_december_level_waits_in_january(saved):
    jobs, runs = saved
    whole = jobs.read(runs["years"])
    parts = [jobs.read(runs[name]) for name in ("2024", "2025")]
    for row, part in zip(whole["years"], parts, strict=True):
        assert row["summary"] == part["years"][0]["summary"]
        assert row["events_sha256"] == part["years"][0]["events_sha256"]
    found = [part["summary"]["level_windows"] for part in parts]
    total = whole["summary"]["level_windows"]
    for key in ("total", "levels"):
        assert total[key] == sum(part[key] for part in found) > 0
    assert total["without"] == {
        reason: sum(part["without"][reason] for part in found) for reason in total["without"]
    }
    # The level of 31 December is waiting when the year ends, and gives an entry on 2 January.
    assert whole["handed_over"] == 1
    path = jobs.store.root / "hypotheses" / runs["years"] / "events-2025.jsonl.gz"
    january = [json.loads(line) for line in gzip.decompress(path.read_bytes()).splitlines()]
    first = january[0]
    assert first["previous"] is None and first["window"]["end_us"] == str(us(2024, 12, 31, 16))
    entry = [e for e in january if e["candidate"] == first["candidate"]][3]
    assert entry["state"] == "tracking" and int(entry["decision_us"]) > us(2025, 1, 2)
    # It is a window of the old year, though its case is told by both.
    assert parts[1]["summary"]["carried_in"] == 1
    assert found[1]["levels"] == parts[1]["summary"]["candidates"] - 1


def test_a_comparison_names_the_hours_of_the_level(saved):
    jobs, runs = saved

    def changed(before, after):
        answer = hypothesis_variants.comparison(jobs, runs[before], runs[after])
        assert answer["reason"] is None
        rows = answer["comparison"]["changes"]
        return {(row["field"], row["name"]): (row["was"], row["became"]) for row in rows}

    assert changed("london", "tokyo") == {("level_hours", None): (LONDON, TOKYO)}
    # A Swing waits for a number of candles and hours do not: that is not a number to compare.
    assert changed("london", "swing") == {
        ("setup", None): (SESSION, SWEEP),
        ("level_hours", None): (LONDON, None),
    }
    same = hypothesis_variants.comparable(jobs, runs["london"])["runs"]
    assert {row["id"] for row in same} == {runs[name] for name in ("tokyo", "swing", "near")}
    [mine] = [row for row in same if row["id"] == runs["tokyo"]]
    assert mine["level_hours"] == TOKYO


def test_other_hours_are_another_variant(saved):
    jobs, runs = saved
    counted = {row["setup"]: row for row in jobs.attempts.summary()["setups"]}
    # Two kinds of hours with a plan, one of them by years, one without a plan and an empty one.
    # On this market the levels of London and Tokyo give the same trades, so they are one attempt.
    london, tokyo = (jobs.read(runs[name])["trades"] for name in ("london", "tokyo"))
    assert london["trades"] == tokyo["trades"] > 0
    assert london["net"]["mean_r"] == tokyo["net"]["mean_r"]
    assert counted[SESSION]["checks"] == 6
    assert counted[SESSION]["variants"] == 4
    assert counted["session-near-test-v1"]["variants"] == 1


def test_a_timeframe_that_changes_nothing_is_not_another_attempt(euro, tmp_path, monkeypatch):
    """Runs saved before the form hid it, and the same trades asked for the way it asks now."""
    monkeypatch.setitem(RULES, SESSION, EASY)
    owner = Store(tmp_path / "owner")
    shutil.copytree(euro.root, owner.root / "fx-m1")
    jobs = HypothesisJobs(owner)
    try:
        plan = {"id": READY[1], "parameters": {"multiple": 2}}

        def ran(number, zone, **parameters):
            req = asked(euro, zone, 300, SESSION, "short", plan, level_hours=LONDON)
            values = {**req.model_dump(), "parameters": parameters}
            value = jobs.read(keep(owner, HypothesisRequest.model_validate(values), number))
            return value["request"]["parameters"], value["spec"], value["trades"]

        saved, spec, first = ran(1, 14_400)
        # Four hours wait 48 candles of 5 minutes, and the saved request leaves it to the server.
        assert saved["reclaim_bars"] is None and spec["reclaim_bars"] == 48
        _, spec, second = ran(2, 300, reclaim_bars=48)
        assert spec["reclaim_bars"] == 48 and first["trades"] > 8
        assert {**first, "evidence_sha256": ""} == {**second, "evidence_sha256": ""}
        # The rules keep the timeframe, but the trades are the same: one attempt.
        assert jobs.attempts.summary()["total"]["variants"] == 1
        ran(3, 300, reclaim_bars=48)
        assert jobs.attempts.summary()["total"]["variants"] == 1
        # Left to the server, the wait is another one, and so are the trades.
        _, spec, third = ran(4, 300)
        assert spec["reclaim_bars"] == 3 and third["trades"] != first["trades"]
        assert jobs.attempts.summary()["total"]["variants"] == 2
    finally:
        jobs.close()
        owner.close()


def test_the_report_tells_the_hours_and_every_window(saved):
    jobs, runs = saved

    def report(name):
        return run_report(jobs, runs[name])["markdown"]

    whole = jobs.read(runs["years"])["summary"]["level_windows"]
    text = report("years")
    rows = [line for line in text.splitlines() if line.startswith("| Разом ")]
    cells = [whole["total"], whole["levels"], whole["total"] - whole["levels"]]
    cells += [whole["without"][key] for key in ("closed", "gap", "not_loaded", "no_quotes")]
    assert any([c.strip() for c in row.split("|")[2:-1]] == [str(c) for c in cells] for row in rows)
    london = report("london")
    assert "Години рівня: 00:00–08:00, час Лондона" in london and "верх" in london
    assert "Чекати зняття" not in london
    # Only what the setup or the target reads is told; the request itself is shown whole.
    for name, zone, swing in (("london", 0, 0), ("no plan", 0, 1), ("swing", 1, 1)):
        rules = report(name).split("## 3.")[0]
        assert ("- Таймфрейм сетапу: " in rules, "| `swing_left` |" in rules) == (zone, swing)
        assert '"swing_left": ' in report(name) and '"zone_tf_s": 3600' in report(name)
    assert "Години рівня" not in report("swing")
    assert "Години рівня: 00:00–08:00, час Лондона" in report("near")
    # A Friday gives no such level: every case waited for something before the period.
    empty = jobs.read(runs["nothing"])["summary"]
    assert empty["candidates"] == empty["carried_in"] > 0
    assert empty["level_windows"]["levels"] == 0
    assert empty["level_windows"]["without"]["closed"] == empty["level_windows"]["total"] == 1
    assert "Години рівня: 21:00–23:00, час Лондона" in report("nothing")


def test_over_http(saved, tmp_path):
    jobs, runs = saved
    owner = shutil.copytree(
        jobs.store.root, tmp_path / "owner", ignore=shutil.ignore_patterns("*.lock")
    )
    with TestClient(create_app(owner, [], TOKEN), base_url=ORIGIN) as http:
        headers = login(http)
        rows = {r["id"]: r for r in http.get(BASE + "/history").json()["data"]["runs"]}
        assert rows[runs["london"]]["level_hours"] == LONDON
        assert "level_hours" not in rows[runs["swing"]]
        page = http.get(f"{BASE}/history/{runs['london']}/transitions").json()["data"]
        first = page["rows"][0]
        assert first["state"] == "await_sweep" and set(first["window"]) == {"start_us", "end_us"}
        body = jobs.read(runs["london"])["request"]
        for change, field in (
            ({"level_hours": None}, "level_hours"),
            ({"level_hours": {**LONDON, "city": "paris"}}, "level_hours.city"),
            ({"level_hours": {**LONDON, "end": "00:00"}}, "level_hours.end"),
            ({"level_hours": {**LONDON, "start": "00:07"}}, "level_hours.start"),
            ({"hours": TOKYO}, "hours.city"),
            ({"parameters": {"sweep_bars": 5}}, "parameters.sweep_bars"),
            ({"setup": SWEEP, "parameters": EASY}, "level_hours"),
            ({"zone_tf_s": 86_400}, "zone_tf_s"),
        ):
            answer = http.post(BASE + "/preflight", json={**body, **change}, headers=headers)
            assert answer.status_code == 422, change
            [detail] = answer.json()["error"]["details"]
            assert detail["field"] == "body." + field


def test_a_damaged_count_of_windows_is_not_a_result(saved, tmp_path):
    """The numbers of windows are checked when a run is saved and read, like all the others."""
    from liqva import hypothesis_history as history

    jobs, runs = saved
    source = jobs.store.root / "hypotheses" / runs["years"]
    for change in ("total", "levels", "gone"):
        stage = tmp_path / change
        stage.mkdir()
        for path in source.iterdir():
            if path.name not in ("manifest.json", "result.json"):
                (stage / path.name).write_bytes(path.read_bytes())
        value = json.loads((source / "result.json").read_bytes())
        if change == "gone":
            del value["summary"]["level_windows"]
        else:
            value["summary"]["level_windows"][change] += 1
        (stage / "result.json").write_bytes(encoded(value))
        with pytest.raises(ValueError, match="invalid_hypothesis_artifact"):
            history.publish(stage, runs["years"])
