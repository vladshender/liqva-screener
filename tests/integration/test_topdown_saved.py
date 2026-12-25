"""Saved runs with layers of context: the counter, the final check, copies and the registry."""

from collections import Counter
from dataclasses import replace
import gzip
import json

from fastapi.testclient import TestClient
import pytest

from liqva import backup, fx_m1, fx_study, hypothesis_history as history, hypothesis_trials
from liqva.api import ORIGIN, create_app
from liqva.domain.conditions import CONDITIONS
from liqva.domain.conditions.base import EARLIER, Verdict, missing
from liqva.domain.setups import SETUPS
from liqva.hypothesis_run import HypothesisRequest, conditions
from liqva.hypothesis_years import compute_any
from liqva.services.hypothesis_jobs import FinalExists, HypothesisJobs
from liqva.storage import Store
from liqva.study_worker import encoded
from tests.integration.saved_hypotheses import interval, layered_value, save, saved_value
from tests.integration.test_api import TOKEN, login
from tests.integration.test_hypothesis_backup import alterations
from tests.integration.test_hypothesis_final import final_of, refusal, us, walk, write
from tests.integration.test_hypothesis_jobs import finished
from tests.integration.test_hypothesis_trials import FINAL as FINAL_YEAR
from tests.integration.test_hypothesis_trials import ORIGIN_RUN, counts
from tests.integration.test_scoped_backup import make, seed
from tests.unit.test_fx_m1 import EURUSD

pytest_plugins = [
    "tests.integration.test_hypothesis_final",
    "tests.integration.test_hypothesis_trials",
]

BASE = "/api/v2/research/hypotheses"
_, _, FVG, SWEEP, *_ = SETUPS
H4, DAY = 14_400, 86_400
ABOVE, BELOW, AROUND = interval("0.1", "2.0"), interval("-2.0", "-0.1"), interval("-1.0", "1.0")
NONE = interval(None, None)


def total(store):
    return hypothesis_trials.Attempts(store).summary()["total"]


def test_every_shown_interval_is_one_check_and_a_repeat_adds_nothing(store):
    zone, trend = (DAY, "fvg_zone", 20), (H4, "trend", 20)
    long = {"setup": FVG}
    save(store, saved_value(ABOVE, **long), 1, 1)
    assert total(store) == counts(1, 1, above=1, unreadable=0)
    # The same setup again with a layer: only the layer is new, and its number may be unnamed.
    save(store, layered_value(ABOVE, [(*zone, BELOW)], **long), 2, 2)
    assert total(store) == counts(2, 2, above=1, below=1, unreadable=0)
    save(store, layered_value(ABOVE, [(*zone, BELOW)], **long), 3, 3)
    save(store, saved_value(ABOVE, **long), 4, 4)
    assert total(store) == counts(2, 2, above=1, below=1, unreadable=0)
    # Two layers: one of them is known, the other one and both together are new.
    pair = [(*zone, BELOW), (*trend, AROUND)]
    save(store, layered_value(ABOVE, pair, NONE, **long), 5, 5)
    assert total(store) == counts(4, 4, above=1, below=1, includes=1, none=1, unreadable=0)
    # Another number of candles, side or period of the same layer is another one.
    save(store, layered_value(ABOVE, [(DAY, "fvg_zone", 21, ABOVE)], **long), 6, 6)
    assert total(store)["checks"] == 5
    save(store, layered_value(ABOVE, [(*zone, ABOVE)], direction="short", **long), 7, 7)
    assert total(store) == counts(7, 7, above=4, below=1, includes=1, none=1, unreadable=0)
    # The other way round: with a layer first, the setup alone afterwards adds nothing.
    save(store, layered_value(AROUND, [(*trend, ABOVE)], setup=SWEEP), 8, 8)
    before = total(store)
    save(store, saved_value(AROUND, setup=SWEEP), 9, 9)
    assert (
        total(store) == before == counts(9, 9, above=5, below=1, includes=2, none=1, unreadable=0)
    )
    # The newest interval stands for the check.
    save(store, layered_value(ABOVE, [(*zone, ABOVE)], **long), 10, 10)
    assert total(store) == counts(9, 9, above=6, includes=2, none=1, unreadable=0)
    # A final check is one, whatever it shows.
    final = {**FINAL_YEAR, "final_of": ORIGIN_RUN}
    save(store, layered_value(ABOVE, pair, NONE, **long, **final), 11, 11)
    assert total(store) == {**counts(9, 9, above=6, includes=2, none=1, unreadable=0), "finals": 1}
    rows = {row["setup"]: row for row in hypothesis_trials.Attempts(store).summary()["setups"]}
    assert (rows[FVG]["checks"], rows[FVG]["finals"], rows[SWEEP]["checks"]) == (7, 1, 2)


def test_final_checks_of_a_setup_and_of_its_layers(scene):
    """With a layer it is another variant; the setup inside a check with layers is already seen."""
    store, jobs, body, _ = scene
    rules = {**body, "setup": SWEEP}
    layer = (H4, "trend", 5)
    alone = save(store, saved_value(ABOVE, **rules), 10)
    layered = save(store, layered_value(ABOVE, [(*layer, ABOVE)], **rules), 11)
    other = save(store, layered_value(ABOVE, [(H4, "trend", 6, ABOVE)], **rules), 12)
    req = final_of(jobs, layered)
    assert req.model_dump()["context"] == [dict(zip(("timeframe_s", "condition", "bars"), layer))]
    # The layers of the saved run are a part of what is checked.
    for context in (None, [{"timeframe_s": H4, "condition": "trend", "bars": 6}]):
        changed = HypothesisRequest.model_validate({**req.model_dump(), "context": context})
        assert refusal(jobs, changed) == "final_mismatch"
    first = finished(jobs, "alone", final_of(jobs, alone))
    assert first["state"] == "succeeded", first
    assert jobs.final_check(alone)["reason"] == "final_exists"
    assert jobs.final_check(layered)["reason"] is None
    second = finished(jobs, "layered", req)
    assert second["state"] == "succeeded", second
    value = jobs.read(second["run_id"])
    assert value["context"]["entries"] == value["comparison"]["entries"] > 0
    with pytest.raises(FinalExists) as caught:
        jobs.admit(req)
    assert caught.value.run_id == second["run_id"]
    # Another number of candles is one more variant.
    assert jobs.final_check(other)["reason"] is None
    assert total(store)["finals"] == 2


def test_a_check_with_layers_uses_up_the_setup_alone(scene):
    store, jobs, body, _ = scene
    rules = {**body, "setup": FVG}
    pair = [(DAY, "trend", 3, ABOVE), (H4, "fvg_zone", 20, ABOVE)]
    final = {**FINAL_YEAR, "final_of": ORIGIN_RUN}
    seen = save(store, layered_value(ABOVE, pair, ABOVE, **{**rules, **final}), 5)
    for value in (
        saved_value(ABOVE, **rules),
        layered_value(ABOVE, pair[:1], **rules),
        layered_value(ABOVE, pair[1:], **rules),
        layered_value(ABOVE, pair, ABOVE, **rules),
    ):
        answer = jobs.final_check(save(store, value, 6))
        assert (answer["reason"], answer["run_id"]) == ("final_exists", seen)
    new = save(store, layered_value(ABOVE, [(DAY, "fvg_zone", 3, ABOVE)], **rules), 7)
    assert jobs.final_check(new)["reason"] is None


@pytest.fixture(scope="module")
def layered_run(tmp_path_factory):
    """One run of the real child process with two layers, and its owner's folder."""
    tmp = tmp_path_factory.mktemp("topdown")
    store = Store(tmp / "owner")
    root = store.root / "fx-m1"
    start = us(2025, 3, 10)
    fx_m1.ingest(root, write(tmp, "a.csv", walk(start, us(2025, 4, 25, 21), 7)), EURUSD)
    [entry] = fx_study.list_series(root)
    names = ("series_id", "series_family", "revision_id", "manifest_sha256")
    body = {
        **{key: entry[key] for key in names},
        "start_us": str(us(2025, 3, 24)),
        "end_us": str(us(2025, 4, 25, 21)),
        "zone_tf_s": 300,
        "direction": "long",
        "setup": FVG,
        "context": [
            {"timeframe_s": DAY, "condition": "trend", "bars": 3},
            {"timeframe_s": H4, "condition": "fvg_zone", "bars": 20},
        ],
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
    raw = gzip.decompress((directory / history.CONTEXT_FILE).read_bytes())
    return [json.loads(line) for line in raw.splitlines()]


def test_a_saved_run_is_shown_copied_restored_and_repeated(layered_run, tmp_path):
    owner, body, run, value = layered_run
    names = {*history.FILES, history.CONTEXT_FILE, history.MANIFEST}
    directory = owner / "hypotheses" / run
    assert {path.name for path in directory.iterdir()} == names
    rows = evidence(directory)
    assert len(rows) == value["context"]["entries"] == value["comparison"]["entries"] > 0
    with TestClient(create_app(owner, [], TOKEN), base_url=ORIGIN) as http:
        headers = login(http)
        [row] = http.get(BASE + "/history").json()["data"]["runs"]
        assert row["context"] == body["context"]
        assert http.get(f"{BASE}/history/{run}").json()["data"] == value
        found = http.get(BASE + "/setups").json()["data"]["conditions"]
        assert found == conditions()
        # The setup, each of the two layers and both together.
        assert http.get(BASE + "/trials").json()["data"]["total"]["checks"] == 4
        for change, field in (
            ({"setup": "fvg-retest-rejection-swing-v1"}, "body.context"),
            (
                {"context": [{**body["context"][0], "timeframe_s": 300}]},
                "body.context.0.timeframe_s",
            ),
            ({"context": [{**body["context"][0], "condition": "x"}]}, "body.context.0.condition"),
            (
                {"context": [body["context"][0], {**body["context"][1], "bars": 0}]},
                "body.context.1.bars",
            ),
        ):
            answer = http.post(BASE + "/preflight", json={**body, **change}, headers=headers)
            assert answer.status_code == 422
            assert answer.json()["error"]["details"][0]["field"] == field
    _, market, _, _ = seed(tmp_path / "seed")
    snap = make(owner, market, tmp_path / "repo")
    prefix = f"owner/hypotheses/{run}/"
    assert {p for p in snap["files"] if p.startswith(prefix)} == {prefix + n for n in names}
    assert backup.verify_snapshot(tmp_path / "repo", snap["snapshot_id"])["status"] == (
        "backup_verified"
    )
    backup.restore(tmp_path / "repo", snap["snapshot_id"], tmp_path / "restored")
    other = Store(tmp_path / "restored" / "owner")
    service = HypothesisJobs(other)
    try:
        assert service.read(run) == value
        copied = other.root / "hypotheses" / run / history.CONTEXT_FILE
        assert copied.read_bytes() == (directory / history.CONTEXT_FILE).read_bytes()
        assert service.start("one", HypothesisRequest.model_validate(body))["run_id"] == run
    finally:
        service.close()
        other.close()


def test_a_damaged_missing_or_extra_file_is_noticed(layered_run, tmp_path):
    owner, _, run, _ = layered_run
    base = tmp_path / "copy"
    directory = base / "hypotheses" / run
    directory.mkdir(parents=True)
    for path in (owner / "hypotheses" / run).iterdir():
        (directory / path.name).write_bytes(path.read_bytes())
    sha = history.hashlib.sha256((directory / history.MANIFEST).read_bytes()).hexdigest()
    assert history.CONTEXT_FILE in history.verify(base, run, sha)
    history.require_exact_files(base, run, sha)
    seen = []
    for case in alterations(directory):
        seen.append(case)
        with pytest.raises((ValueError, OSError)):
            history.require_exact_files(base, run, sha)
            history.verify(base, run, sha)
            pytest.fail(case)
    assert {f"damaged {history.CONTEXT_FILE}", f"missing {history.CONTEXT_FILE}"} <= set(seen)


def test_only_evidence_that_the_result_names_is_published(layered_run, tmp_path):
    owner, _, run, value = layered_run
    rows = evidence(owner / "hypotheses" / run)
    lines = [encoded(row) + b"\n" for row in rows]

    def published(name, context=lines, result=value, extra=()):
        stage = tmp_path / name
        stage.mkdir()
        for file in ("request.json", "source.json", "events.jsonl"):
            (stage / file).write_bytes((owner / "hypotheses" / run / file).read_bytes())
        (stage / "result.json").write_bytes(encoded(result))
        if context is not None:
            (stage / history.CONTEXT_FILE).write_bytes(gzip.compress(b"".join(context), mtime=0))
        return history.publish(stage, str(history.UUID(int=len(list(tmp_path.iterdir())))))

    assert published("whole")
    changed = rows[0] | {
        "layers": [rows[0]["layers"][0] | {"state": "other!"}, rows[0]["layers"][1]]
    }
    fewer = {**value, "context": {**value["context"], "entries": len(rows) - 1}}
    without = {key: item for key, item in value.items() if key != "context"}
    for name, arguments in {
        "one line less": {"context": lines[:-1]},
        "one line more": {"context": [*lines, lines[-1]]},
        "another line": {"context": [encoded(changed) + b"\n", *lines[1:]]},
        "no file": {"context": None},
        "another count": {"result": fewer},
        "no groups": {"result": without},
    }.items():
        with pytest.raises((ValueError, OSError)):
            published(name, **arguments)
            pytest.fail(name)


def odd(view):
    """A condition that exists only here: the last known close is an odd number of points."""
    for candle in reversed(view.candles[-view.bars :]):
        if candle.kind == "not_loaded":
            return missing(candle)
        if candle.prices is not None:
            point = int(candle.prices.close.scaleb(5))
            state = "match" if point % 2 else "other"
            return Verdict(
                state, "odd" if point % 2 else "even", (candle,), {"point": candle.prices.close}
            )
    return EARLIER


def test_a_condition_added_to_the_registry_needs_nothing_else(layered_run, tmp_path, monkeypatch):
    """From the request to the saved result, the counter and the history: by its declaration."""
    owner, body, _, _ = layered_run
    given = replace(
        CONDITIONS["trend"],
        id="odd_close",
        name="Непарне закриття",
        short="непарне закриття",
        state=odd,
    )
    monkeypatch.setitem(CONDITIONS, "odd_close", given)
    assert conditions()[-1]["id"] == "odd_close"
    req = HypothesisRequest.model_validate(
        {**body, "context": [{"timeframe_s": 900, "condition": "odd_close", "bars": 4}]}
    )
    stage = tmp_path / "stage"
    stage.mkdir()
    detail = compute_any(owner / "fx-m1", req, stage)
    groups = detail["context"]["layers"][0]["groups"]
    rows = [
        json.loads(x)
        for x in gzip.decompress((stage / history.CONTEXT_FILE).read_bytes()).splitlines()
    ]
    states = Counter()
    for row in rows:
        [layer] = row["layers"]
        close = layer["candles"][0]["close"]
        assert layer["levels"] == {"point": close}
        assert layer["state"] == ("match" if int(close.replace(".", "")) % 2 else "other")
        states[layer["state"]] += 1
    assert states["match"] and states["other"]
    assert {key: group["entries"] for key, group in groups.items()} == {
        key: states[key] for key in ("match", "other", "unknown")
    }
    (stage / "request.json").write_bytes(encoded(req.model_dump()))
    (stage / "source.json").write_bytes(b"{}")
    identifier = ORIGIN_RUN
    sha = history.publish(stage, identifier)
    (tmp_path / "hypotheses").mkdir()
    (tmp_path / identifier).rename(tmp_path / "hypotheses" / identifier)
    value = history.verified_result(tmp_path, identifier, sha)
    assert history.overview(tmp_path, identifier, sha)["context"] == req.model_dump()["context"]
    shown = hypothesis_trials.Attempt.of(value)
    assert [attempt.variant[2:] for attempt in shown] == [(), ("900|odd_close|4",)]
