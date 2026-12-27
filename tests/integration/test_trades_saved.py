"""Saved runs with a plan: the counter, the final check, copies, damage and the registry."""

from collections import Counter
import gzip
import json

from fastapi.testclient import TestClient
import pytest

from liqva import backup, fx_m1, hypothesis_history as history, hypothesis_trades, hypothesis_trials
from liqva.api import ORIGIN, create_app
from liqva.hypothesis_run import HypothesisRequest
from liqva.hypothesis_years import compute_any
from liqva.services.hypothesis_jobs import FinalExists, HypothesisJobs
from liqva.storage import Store
from liqva.study_worker import encoded
from tests.integration.long_market import FVG, SWEEP
from tests.integration.saved_hypotheses import interval, planned_value, save, saved_value
from tests.integration.short_years import pin
from tests.integration.test_api import TOKEN, login
from tests.integration.test_hypothesis_backup import alterations
from tests.integration.test_hypothesis_final import final_of, refusal, us, walk, write
from tests.integration.test_hypothesis_jobs import finished
from tests.integration.test_hypothesis_trials import FINAL as FINAL_YEAR
from tests.integration.test_hypothesis_trials import ORIGIN_RUN, counts
from tests.integration.test_scoped_backup import make, seed
from tests.integration.trade_market import HOLD, READY, offer, with_spread
from tests.unit.test_fx_m1 import EURUSD

pytest_plugins = [
    "tests.integration.test_hypothesis_final",
    "tests.integration.test_hypothesis_trials",
]

BASE = "/api/v2/research/hypotheses"
H4 = 14_400
ABOVE, BELOW, AROUND = interval("0.1", "2.0"), interval("-2.0", "-0.1"), interval("-1.0", "1.0")
NONE = interval(None, None)
NEAREST, SWING = {"id": READY[0]}, {"id": READY[2]}


def multiple(value):
    return {"id": READY[1], "parameters": {"multiple": value}}


def total(store):
    return hypothesis_trials.Attempts(store).summary()["total"]


def test_a_plan_and_its_numbers_are_a_part_of_the_variant(store):
    save(store, saved_value(ABOVE, setup=FVG), 1, 1)
    save(store, planned_value(BELOW, NEAREST, setup=FVG), 2, 2)
    assert total(store) == counts(2, 2, above=1, below=1, unreadable=0)
    # A repeat of either adds nothing.
    save(store, planned_value(BELOW, NEAREST, setup=FVG), 3, 3)
    save(store, saved_value(ABOVE, setup=FVG), 4, 4)
    assert total(store) == counts(2, 2, above=1, below=1, unreadable=0)
    save(store, planned_value(AROUND, SWING, setup=FVG), 5, 5)
    save(store, planned_value(NONE, multiple(2), setup=FVG), 6, 6)
    save(store, planned_value(ABOVE, multiple(3), setup=FVG), 7, 7)
    # The usual number is the same whether it was named or not.
    save(store, planned_value(NONE, {"id": READY[1]}, setup=FVG), 8, 8)
    assert total(store) == counts(5, 5, above=2, below=1, includes=1, none=1, unreadable=0)
    # Layers of context divide the entries of one plan.
    layer = (H4, "trend", 5)
    save(store, planned_value(ABOVE, multiple(3), [(*layer, BELOW)], setup=FVG), 9, 9)
    save(store, planned_value(AROUND, SWING, [(*layer, BELOW)], setup=FVG), 10, 10)
    assert total(store) == counts(7, 7, above=2, below=3, includes=1, none=1, unreadable=0)


def test_final_checks_repeat_the_plan(scene):
    store, jobs, body, _ = scene
    rules = {**body, "setup": SWEEP}
    without = save(store, saved_value(ABOVE, **rules), 10)
    two = save(store, planned_value(ABOVE, multiple(2), **rules), 11)
    three = save(store, planned_value(ABOVE, multiple(3), **rules), 12)
    vague = save(store, planned_value(NONE, NEAREST, **rules), 13)
    assert jobs.final_check(vague)["reason"] == "final_no_interval"
    req = final_of(jobs, two)
    assert req.model_dump()["plan"] == multiple(2)
    for plan in (None, multiple(3), SWING):
        changed = {k: v for k, v in req.model_dump().items() if k != "plan"}
        changed |= {} if plan is None else {"plan": plan}
        assert refusal(jobs, HypothesisRequest.model_validate(changed)) == "final_mismatch"
    job = finished(jobs, "planned", req)
    assert job["state"] == "succeeded", job
    value = jobs.read(job["run_id"])
    assert value["request"]["plan"] == multiple(2)
    assert value["trades"]["entries"] > 0 and "comparison" not in value
    with pytest.raises(FinalExists) as caught:
        jobs.admit(req)
    assert caught.value.run_id == job["run_id"]
    # Neither another number of the plan nor the setup without a plan is used up.
    assert jobs.final_check(three)["reason"] is None
    assert jobs.final_check(without)["reason"] is None
    assert total(store)["finals"] == 1


def test_a_final_check_with_a_plan_and_layers_uses_up_the_plan_alone(scene):
    store, jobs, body, _ = scene
    rules = {**body, "setup": FVG}
    final = {**FINAL_YEAR, "final_of": ORIGIN_RUN}
    layer = [(H4, "trend", 5, ABOVE)]
    seen = save(store, planned_value(ABOVE, SWING, layer, **{**rules, **final}), 5)
    for value in (
        planned_value(ABOVE, SWING, **rules),
        planned_value(ABOVE, SWING, layer, **rules),
    ):
        answer = jobs.final_check(save(store, value, 6))
        assert (answer["reason"], answer["run_id"]) == ("final_exists", seen)
    assert jobs.final_check(save(store, saved_value(ABOVE, **rules), 7))["reason"] is None


@pytest.fixture(scope="module")
def traded_run(tmp_path_factory):
    """One run of the real child process with a plan and a layer, and its owner's folder."""
    tmp = tmp_path_factory.mktemp("traded")
    store = Store(tmp / "owner")
    root = store.root / "fx-m1"
    data = with_spread(walk(us(2025, 3, 10), us(2025, 4, 25, 21), 7))
    fx_m1.ingest(root, write(tmp, "a.csv", data), EURUSD)
    body = {
        **pin(root, EURUSD),
        "start_us": str(us(2025, 3, 24)),
        "end_us": str(us(2025, 4, 25, 21)),
        "zone_tf_s": 300,
        "direction": "short",
        "setup": FVG,
        "plan": multiple(3),
        "context": [{"timeframe_s": H4, "condition": "trend", "bars": 3}],
    }
    jobs = HypothesisJobs(store)
    try:
        job = finished(jobs, "one", HypothesisRequest.model_validate(body))
        assert job["state"] == "succeeded", job
        value = jobs.read(job["run_id"])
    finally:
        jobs.close()
        store.close()
    return store.root, body, job["run_id"], value


def evidence(directory):
    raw = gzip.decompress((directory / history.TRADES_FILE).read_bytes())
    return [json.loads(line) for line in raw.splitlines()]


def test_a_saved_run_is_shown_copied_restored_and_repeated(traded_run, tmp_path):
    owner, body, run, value = traded_run
    names = {*history.FILES, history.CONTEXT_FILE, history.TRADES_FILE, history.MANIFEST}
    directory = owner / "hypotheses" / run
    assert {path.name for path in directory.iterdir()} == names
    told = value["trades"]
    assert len(evidence(directory)) == told["entries"] == value["context"]["entries"] > 0
    with TestClient(create_app(owner, [], TOKEN), base_url=ORIGIN) as http:
        headers = login(http)
        [row] = http.get(BASE + "/history").json()["data"]["runs"]
        assert row["plan"] == body["plan"]
        assert (row["reached"], row["comparison"]) == (None, None)
        main = told["net"]["against_random"]
        assert row["trades"] == {
            "trades": told["trades"],
            "after_spread": True,
            "mean_r": told["net"]["mean_r"],
            **{key: told["net"][key] for key in ("mean_ci_low_r", "mean_ci_high_r")},
            "reserve_ci_low_r": told["net"]["reserve"]["mean_ci_low_r"],
            **{key: main[key] for key in history.TRADES},
        }
        assert http.get(f"{BASE}/history/{run}").json()["data"] == value
        found = http.get(BASE + "/setups").json()["data"]
        assert found["plans"] == hypothesis_trades.catalogue()
        offered = {item["id"]: item["plans"] for item in found["setups"]}
        assert offered[FVG] == offered[SWEEP] == list(READY)
        assert sum(map(bool, offered.values())) == 3
        # The plan alone and its layer.
        assert http.get(BASE + "/trials").json()["data"]["total"]["checks"] == 2
        for change, field in (
            ({"setup": "fvg-retest-rejection-swing-v1", "context": None}, "body.plan.id"),
            ({"plan": {"id": "x"}}, "body.plan.id"),
            ({"plan": multiple(0)}, "body.plan.parameters.multiple"),
            ({"plan": {**NEAREST, "parameters": {"multiple": 2}}}, "body.plan.parameters.multiple"),
        ):
            answer = http.post(BASE + "/preflight", json={**body, **change}, headers=headers)
            assert answer.status_code == 422
            assert answer.json()["error"]["details"][0]["field"] == field
    _, market, _, _ = seed(tmp_path / "seed")
    snap = make(owner, market, tmp_path / "repo")
    prefix = f"owner/hypotheses/{run}/"
    assert {p for p in snap["files"] if p.startswith(prefix)} == {prefix + n for n in names}
    verified = backup.verify_snapshot(tmp_path / "repo", snap["snapshot_id"])
    assert verified["status"] == "backup_verified"
    backup.restore(tmp_path / "repo", snap["snapshot_id"], tmp_path / "restored")
    other = Store(tmp_path / "restored" / "owner")
    service = HypothesisJobs(other)
    try:
        assert service.read(run) == value
        copied = other.root / "hypotheses" / run / history.TRADES_FILE
        assert copied.read_bytes() == (directory / history.TRADES_FILE).read_bytes()
        assert service.start("one", HypothesisRequest.model_validate(body))["run_id"] == run
    finally:
        service.close()
        other.close()


def test_a_damaged_missing_or_extra_file_is_noticed(traded_run, tmp_path):
    owner, _, run, _ = traded_run
    base = tmp_path / "copy"
    directory = base / "hypotheses" / run
    directory.mkdir(parents=True)
    for path in (owner / "hypotheses" / run).iterdir():
        (directory / path.name).write_bytes(path.read_bytes())
    sha = history.hashlib.sha256((directory / history.MANIFEST).read_bytes()).hexdigest()
    assert history.TRADES_FILE in history.verify(base, run, sha)
    history.require_exact_files(base, run, sha)
    seen = []
    for case in alterations(directory):
        seen.append(case)
        with pytest.raises((ValueError, OSError)):
            history.require_exact_files(base, run, sha)
            history.verify(base, run, sha)
            pytest.fail(case)
    assert {f"damaged {history.TRADES_FILE}", f"missing {history.TRADES_FILE}"} <= set(seen)


def test_only_evidence_that_the_result_names_is_published(traded_run, tmp_path):
    owner, _, run, value = traded_run
    source = owner / "hypotheses" / run
    rows = evidence(source)
    lines = [encoded(row) + b"\n" for row in rows]

    def published(name, trades=lines, result=value):
        stage = tmp_path / name
        stage.mkdir()
        for file in ("request.json", "source.json", "events.jsonl", history.CONTEXT_FILE):
            (stage / file).write_bytes((source / file).read_bytes())
        (stage / "result.json").write_bytes(encoded(result))
        if trades is not None:
            (stage / history.TRADES_FILE).write_bytes(gzip.compress(b"".join(trades), mtime=0))
        return history.publish(stage, str(history.UUID(int=len(list(tmp_path.iterdir())))))

    assert published("whole")
    changed = encoded(rows[0] | {"decision_us": "1"}) + b"\n"
    fewer = {**value, "trades": {**value["trades"], "entries": len(rows) - 1}}
    without = {key: item for key, item in value.items() if key != "trades"}
    for name, arguments in {
        "one line less": {"trades": lines[:-1]},
        "one line more": {"trades": [*lines, lines[-1]]},
        "another line": {"trades": [changed, *lines[1:]]},
        "no file": {"trades": None},
        "another count": {"result": fewer},
        "no numbers": {"result": without},
        "both ways of counting": {"result": {**value, "comparison": NONE}},
    }.items():
        with pytest.raises((ValueError, OSError)):
            published(name, **arguments)
            pytest.fail(name)


def test_a_plan_added_to_the_registry_needs_nothing_else(traded_run, tmp_path, monkeypatch):
    """From the request to the saved result, the counter and the history: by its declaration."""
    owner, body, _, _ = traded_run
    offer(monkeypatch, HOLD)
    assert hypothesis_trades.catalogue()[-1]["reasons"]["too_wide"] == "Стоп надто далекий"
    req = HypothesisRequest.model_validate(
        {**body, "plan": {"id": HOLD.id, "parameters": {"more": 40}}}
    )
    stage = tmp_path / "stage"
    stage.mkdir()
    detail = compute_any(owner / "fx-m1", req, stage)
    rows = evidence(stage)
    reasons = Counter(row["reason"] for row in rows)
    assert detail["trades"]["no_trade"]["too_wide"] == reasons["too_wide"]
    assert detail["trades"]["trades"] == reasons[None] > 0
    # Its trades last longer than the closure of the market, so whole weeks are drawn.
    assert detail["trades"]["interval_unit"] == "weeks"
    assert detail["trades"]["net"]["ends"]["market_closed"] == 0
    (stage / "request.json").write_bytes(encoded(req.model_dump()))
    (stage / "source.json").write_bytes(b"{}")
    sha = history.publish(stage, ORIGIN_RUN)
    (tmp_path / "hypotheses").mkdir()
    (tmp_path / ORIGIN_RUN).rename(tmp_path / "hypotheses" / ORIGIN_RUN)
    value = history.verified_result(tmp_path, ORIGIN_RUN, sha)
    assert history.overview(tmp_path, ORIGIN_RUN, sha)["plan"] == req.model_dump()["plan"]
    shown = hypothesis_trials.Attempt.of(value)
    assert [attempt.variant[2:] for attempt in shown] == [
        (f'plan|{HOLD.id}|{{"more": 40}}',),
        (f'plan|{HOLD.id}|{{"more": 40}}', f"{H4}|trend|3"),
    ]
