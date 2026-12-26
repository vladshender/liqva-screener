"""Saved runs with hours or a required larger timeframe: the counter, the final check, comparison,
the report and the registries."""

from collections import Counter
from dataclasses import replace
import gzip
import hashlib
import json

from fastapi.testclient import TestClient
import pytest

from liqva import hypothesis_history as history, hypothesis_variants
from liqva.api import ORIGIN, create_app
from liqva.domain.conditions import CONDITIONS
from liqva.domain.conditions.base import EARLIER, Verdict
from liqva.domain.v2 import TimeRange
from liqva.hypothesis_report_trades import hours_text
from liqva.hypothesis_run import HypothesisRequest
from liqva.hypothesis_trials import Attempt
from liqva.services.hypothesis_jobs import HypothesisJobs
from liqva.storage import Store
from tests.integration.long_market import SWEEP, export, store as market_of
from tests.integration.saved_hypotheses import planned_value, save
from tests.integration.short_years import pin
from tests.integration.test_api import TOKEN, login
from tests.integration.test_hypothesis_final import final_of, refusal
from tests.integration.test_hypothesis_jobs import finished
from tests.integration.test_hypothesis_report import section
from tests.integration.test_hypothesis_trials import FINAL as FINAL_YEAR
from tests.integration.test_hypothesis_trials import ORIGIN_RUN, counts
from tests.integration.test_trades_saved import (
    ABOVE,
    AROUND,
    BASE,
    BELOW,
    H4,
    NONE,
    multiple,
    total,
)
from tests.integration.test_variant_runs import CloseSpec, declare, keep
from tests.integration.trade_market import EURUSD, HOLD, RULES, with_spread
from tests.unit.test_fx_m1 import us

pytest_plugins = [
    "tests.integration.test_hypothesis_final",
    "tests.integration.test_hypothesis_trials",
]

MORNING = {"city": "london", "start": "08:00", "end": "11:00"}
LATER = {**MORNING, "end": "12:00"}
YORK = {**MORNING, "city": "new_york"}
TREND, OTHER = (H4, "trend", 5), (H4, "trend", 6)
PERIOD = TimeRange(us(2025, 1, 5, 22), us(2025, 1, 31, 22))


def demanded(alone, *layers, **request):
    """A saved run that requires its layers: there are no groups, only the main number."""
    value = planned_value(alone, multiple(2), **request)
    context = [dict(zip(("timeframe_s", "condition", "bars"), layer)) for layer in layers]
    asked = HypothesisRequest.model_validate(
        {**value["request"], "context": context, "context_required": True}
    )
    value["request"] = asked.model_dump()
    empty = hashlib.sha256(b"").hexdigest()
    return {**value, "context": {"layers": context, "entries": 0, "evidence_sha256": empty}}


def test_what_is_another_variant(store):
    rules = {"setup": SWEEP}
    save(store, planned_value(ABOVE, multiple(2), **rules), 1, 1)
    save(store, planned_value(BELOW, multiple(2), hours=MORNING, **rules), 2, 2)
    save(store, planned_value(BELOW, multiple(2), hours=MORNING, **rules), 3, 3)
    assert total(store) == counts(2, 2, above=1, below=1, unreadable=0)
    # Other hours or another city.
    save(store, planned_value(BELOW, multiple(2), hours=LATER, **rules), 4, 4)
    save(store, planned_value(BELOW, multiple(2), hours=YORK, **rules), 5, 5)
    assert total(store) == counts(4, 4, above=1, below=3, unreadable=0)
    # The same layer divides the entries or is required: one variant, the newest interval.
    save(store, planned_value(ABOVE, multiple(2), [(*TREND, AROUND)], **rules), 6, 6)
    assert total(store) == counts(5, 5, above=1, below=3, includes=1, unreadable=0)
    save(store, demanded(ABOVE, TREND, **rules), 7, 7)
    assert total(store) == counts(5, 5, above=2, below=3, unreadable=0)
    save(store, demanded(ABOVE, OTHER, **rules), 8, 8)
    assert total(store)["variants"] == 6
    # Two required layers are one variant, not three.
    pair = (86_400, "trend", 5), TREND
    save(store, demanded(ABOVE, *pair, **rules), 9, 9)
    assert total(store)["variants"] == 7
    both = [(*pair[0], NONE), (*pair[1], ABOVE)]
    save(store, planned_value(ABOVE, multiple(2), both, NONE, **rules), 10, 10)
    assert total(store)["variants"] == 8  # Only the day alone is new.
    # The hours belong to a variant together with the layers.
    save(store, demanded(ABOVE, TREND, hours=MORNING, **rules), 11, 11)
    assert total(store)["variants"] == 9
    save(store, planned_value(ABOVE, multiple(2), [(*TREND, ABOVE)], hours=MORNING, **rules), 12)
    assert total(store)["variants"] == 9


def test_a_final_check_carries_the_conditions_and_is_done_once(scene):
    store, jobs, body, _ = scene
    rules = {**body, "setup": SWEEP}
    timed = save(store, planned_value(ABOVE, multiple(2), hours=MORNING, **rules), 10)
    needed = save(store, demanded(ABOVE, TREND, hours=MORNING, **rules), 11)
    req = final_of(jobs, needed)
    told = req.model_dump()
    assert (told["hours"], told["context_required"]) == (MORNING, True)
    for change in (
        {"hours": None},
        {"hours": LATER},
        {"hours": YORK},
        {"context_required": None},
        {"context_required": None, "context": None},
    ):
        changed = HypothesisRequest.model_validate({**told, **change})
        assert refusal(jobs, changed) == "final_mismatch", change
    job = finished(jobs, "conditions", req)
    assert job["state"] == "succeeded", job
    value = jobs.read(job["run_id"])
    assert value["request"] == told
    assert (
        sum(value["trades"]["no_trade"].values()) + value["trades"]["trades"]
        == (value["trades"]["entries"])
    )
    # What it showed of the year is seen; the hours without the layer are not.
    again = jobs.final_check(needed)
    assert (again["reason"], again["run_id"]) == ("final_exists", job["run_id"])
    assert jobs.final_check(timed)["reason"] is None
    assert total(store)["finals"] == 1


def test_a_final_check_that_divided_by_a_layer_has_shown_the_required_one(scene):
    store, jobs, body, _ = scene
    rules = {**body, "setup": SWEEP}
    final = {**FINAL_YEAR, "final_of": ORIGIN_RUN}
    seen = save(
        store, planned_value(ABOVE, multiple(2), [(*TREND, ABOVE)], **{**rules, **final}), 5
    )
    answer = jobs.final_check(save(store, demanded(ABOVE, TREND, **rules), 6))
    assert (answer["reason"], answer["run_id"]) == ("final_exists", seen)
    assert jobs.final_check(save(store, demanded(ABOVE, OTHER, **rules), 7))["reason"] is None
    timed = demanded(ABOVE, TREND, hours=MORNING, **rules)
    assert jobs.final_check(save(store, timed, 8))["reason"] is None


def rising(view):
    """A condition that exists only here: the last known candle closed above its opening."""
    for candle in reversed(view.candles):
        if candle.prices is not None:
            up = candle.prices.close > candle.prices.open
            state = "match" if up == (view.direction == "long") else "other"
            return Verdict(state, "up" if up else "down", (candle,))
    return EARLIER


LAYER = {"timeframe_s": H4, "condition": "rising_test", "bars": 3}
WINDOW = {"city": "new_york", "start": "19:00", "end": "14:00"}
RUNS = {
    "free": {},
    "divided": {"context": [LAYER]},
    "timed": {"hours": WINDOW},
    "needed": {"context": [LAYER], "context_required": True},
    "both": {"hours": WINDOW, "context": [LAYER], "context_required": True},
    "both again": {"hours": WINDOW, "context": [LAYER], "context_required": True},
    "none": {"hours": {"city": "london", "start": "22:01", "end": "22:06"}},
}


@pytest.fixture(scope="module")
def conditions(tmp_path_factory):
    """A setup, a plan and a condition that only tests have go the whole way by declaration."""
    tmp = tmp_path_factory.mktemp("conditions")
    root = market_of(tmp / "owner", with_spread(export(PERIOD, 21)))
    owner = Store(tmp / "owner")
    HypothesisJobs(owner).close()  # Its tables.
    with pytest.MonkeyPatch.context() as patch:
        setup = declare(patch)
        assert setup == CloseSpec().version
        given = CONDITIONS["trend"]
        given = replace(given, id="rising_test", name="Свічка росте", state=rising)
        patch.setitem(CONDITIONS, given.id, replace(given, short="свічка в бік входу"))
        runs = {}
        for number, (name, more) in enumerate(RUNS.items(), 1):
            body = {
                **pin(root, EURUSD),
                "start_us": str(PERIOD.start_us),
                "end_us": str(PERIOD.end_us),
                "direction": "long",
                "zone_tf_s": 900,
                "observation_tf_s": 300,
                "setup": setup,
                "parameters": RULES[SWEEP],
                "plan": {"id": HOLD.id, "parameters": {"more": 40}},
                **more,
            }
            runs[name] = keep(owner, HypothesisRequest.model_validate(body), number)
        owner.close()
        yield owner.root, runs


@pytest.fixture
def tested(conditions):
    owner = Store(conditions[0])
    jobs = HypothesisJobs(owner)
    try:
        yield jobs, conditions[1]
    finally:
        jobs.close()
        owner.close()


def evidence(jobs, run, name=history.TRADES_FILE):
    raw = (jobs.store.root / "hypotheses" / run / name).read_bytes()
    return [json.loads(line) for line in gzip.decompress(raw).splitlines()]


def test_conditions_of_a_test_setup_plan_and_layer(tested):
    jobs, runs = tested
    values = {name: jobs.read(run) for name, run in runs.items()}
    assert len({value["spec_id"] for value in values.values()}) == 1
    needed, group = values["needed"], values["divided"]["context"]["layers"][0]["groups"]["match"]
    assert needed["trades"]["trades"] == group["trades"] > 0
    assert needed["trades"]["net"]["mean_r"] == group["net"]["mean_r"]
    rows = {name: evidence(jobs, run) for name, run in runs.items()}
    reasons = Counter(row["reason"] for row in rows["both"])
    assert {"outside_hours", "condition_not_met", None} <= set(reasons)
    refused = {
        name: {row["candidate"] for row in rows[name] if row["reason"] in ("outside_hours", why)}
        for name, why in (
            ("timed", ""),
            ("needed", "condition_not_met"),
            ("both", "condition_not_met"),
        )
    }
    assert refused["both"] == refused["timed"] | refused["needed"]
    variants = {name: [a.variant for a in Attempt.of(value)] for name, value in values.items()}
    assert variants["needed"] == variants["divided"][1:]
    assert variants["both"] == [(*variants["timed"][0], variants["needed"][0][-1])]
    assert variants["free"] == variants["divided"][:1]


def test_runs_that_differ_by_a_condition_are_compared(tested):
    jobs, runs = tested

    def ask(one, two):
        return hypothesis_variants.comparison(jobs, runs[one], runs[two])

    def changed(one, two):
        rows = ask(one, two)["comparison"]["changes"]
        return {(x["field"], x["name"]): (x["was"], x["became"]) for x in rows}

    assert changed("free", "timed") == {("hours", None): (None, WINDOW)}
    # Dividing by a layer is not a change; requiring it is, also after a run that divides.
    for one in ("free", "divided"):
        assert changed(one, "needed") == {("context", None): (None, [LAYER])}
    assert changed("timed", "needed") == {
        ("hours", None): (WINDOW, None),
        ("context", None): (None, [LAYER]),
    }
    for one, two in (("free", "divided"), ("both", "both again")):
        assert ask(one, two) == {"reason": "same_variant", "comparison": None}
    groups = ask("free", "both")["comparison"]["groups"]
    # A condition only takes trades away, and those that stay are the same.
    assert groups["added"]["trades"] == 0 < groups["removed"]["trades"]
    assert groups["common"]["was_mean_r"] == groups["common"]["became_mean_r"] is not None
    listed = hypothesis_variants.comparable(jobs, runs["free"])["runs"]
    assert {row["id"] for row in listed} == {
        runs[name] for name in ("timed", "needed", "both", "both again", "none")
    }
    shown = next(row for row in listed if row["id"] == runs["both"])
    assert (shown["hours"], shown["context_required"]) == (WINDOW, True)


def test_the_report_tells_the_way_of_the_entries(conditions):
    root, runs = conditions
    with TestClient(create_app(root, [], TOKEN), base_url=ORIGIN) as http:
        login(http)

        def report(name):
            answer = http.get(f"{BASE}/history/{runs[name]}/report")
            return answer.json()["data"]["markdown"]

        texts = {name: report(name) for name in ("free", "divided", "both", "none")}
        told = http.get(f"{BASE}/history/{runs['both']}").json()["data"]["trades"]
    text = texts["both"]
    count = told["no_trade"]
    rest = sum(count.values()) - count["outside_hours"]
    rest -= count["condition_not_met"] + count["condition_unknown"]
    assert (
        f"- Шлях: входів {told['entries']} → поза годинами {count['outside_hours']} → умову не "
        f"виконано {count['condition_not_met']} → умова невідома {count['condition_unknown']} → "
        f"немає угоди за планом {rest} → угод {told['trades']}\n"
    ) in section(text, "Головне")
    assert "- Години входу: 19:00–14:00 наступного дня, час Нью-Йорка\n" in section(text, "Що це")
    assert "- Старший таймфрейм як умова входу: 4 год: свічка в бік входу\n" in text
    assert "години за часом Нью-Йорка" in text and "години UTC, той самий бік" not in text
    layers = section(text, "Старший таймфрейм")
    assert "обов’язкова умова" in layers
    assert "Не виконано |" not in layers and "нічого не відсіює" not in layers
    assert "інший варіант" in section(text, "Скільки вже перевіряли")
    empty = section(texts["none"], "Головне")
    assert "Угод немає: години входу не пропустили жодного входу." in empty and "→ угод 0" in empty
    for name in ("free", "divided"):
        for word in ("Години входу", "Шлях: входів", "умова входу", "за часом"):
            assert word not in texts[name]


def test_words_of_a_window():
    assert hours_text(MORNING) == "08:00–11:00, час Лондона"
    assert hours_text({**YORK, "start": "19:00", "end": "00:00"}) == "19:00–00:00, час Нью-Йорка"


def test_a_fault_names_its_field(conditions):
    root, runs = conditions
    with TestClient(create_app(root, [], TOKEN), base_url=ORIGIN) as http:
        headers = login(http)
        body = http.get(f"{BASE}/history/{runs['free']}").json()["data"]["request"]
        without = {k: v for k, v in body.items() if k != "plan"}
        for given, change, field in (
            (without, {"hours": MORNING}, "body.hours"),
            (body, {"hours": {**MORNING, "end": "08:00"}}, "body.hours.end"),
            (body, {"hours": {**MORNING, "end": "08:04"}}, "body.hours.end"),
            (body, {"hours": {**MORNING, "city": "paris"}}, "body.hours.city"),
            (body, {"hours": {**MORNING, "start": "8:00"}}, "body.hours.start"),
            (body, {"context_required": True}, "body.context_required"),
        ):
            answer = http.post(BASE + "/preflight", json={**given, **change}, headers=headers)
            assert answer.status_code == 422, field
            assert answer.json()["error"]["details"][0]["field"] == field
