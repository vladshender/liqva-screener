"""Two variants that made the same trades are one attempt, in the counter and in the final check."""

import hashlib

import pytest

from liqva import hypothesis_history as history, hypothesis_trials as trials
from liqva.services.hypothesis_jobs import HypothesisJobs
from liqva.study_worker import encoded
from tests.integration.saved_hypotheses import in_r, interval, planned_value, save, saved_value
from tests.integration.test_hypothesis_trials import FINAL, ORIGIN_RUN, Y2024, counts

pytest_plugins = ["tests.integration.test_hypothesis_trials"]

SWEEP = "swing-sweep-reclaim-v2"
ABOVE, BELOW, AROUND = interval("0.1", "2.0"), interval("-2.0", "-0.1"), interval("-1.0", "1.0")
TWO, THREE = ({"id": "risk-multiple-v1", "parameters": {"multiple": n}} for n in (2, 3))
H4 = 14_400
Y2023 = {"start_us": "1672531200000000", "end_us": "1704060000000000"}


def trade(at, *, stop=100, target=300, points=200, net=197, reason=None, cause=None, random=7):
    """One line of evidence, with the fields that a run writes."""
    line = {"candidate": f"c{at}", "decision_us": str(at), "entry_us": str(at + 1)}
    line |= {"price": "150", "spread": "3", "reason": reason}
    if reason is not None:
        return line
    ended = {"end": "target", "minute_us": str(at + 9), "price": str(target), "doubtful": False}
    return {
        **line,
        "stop": str(stop),
        "target": str(target),
        "gross": {**ended, "points": str(points)},
        "net": None
        if net is None
        else {**ended, "points": str(net)} | ({} if cause is None else {"cause": cause}),
        "nights": 0,
        "random": {"ends": {}, "points": str(random)},
    }


def traded(store, number, rows, told=ABOVE, plan=TWO, states=None, met=None, **request):
    """A saved run with these trades; `states` say what one layer saw at every entry."""
    if states is None:
        value = planned_value(told, plan, **{"setup": SWEEP, **request})
    else:
        layer = [(H4, "trend", 5, met or AROUND)]
        value = planned_value(told, plan, layer, **{"setup": SWEEP, **request})
        seen = [
            {"candidate": row["candidate"], "layers": [{"state": state}]}
            for row, state in zip(rows, states, strict=True)
        ]
    evidence = {"trades": rows} | ({} if states is None else {"context": seen})
    for name, lines in evidence.items():
        raw = b"".join(encoded(line) + b"\n" for line in lines)
        evidence[name] = raw
        value[name] |= {"entries": len(lines), "evidence_sha256": hashlib.sha256(raw).hexdigest()}

    def summed(some):
        done = [row for row in some if row["reason"] is None]
        net = in_r(told)["net"] | {"mean_r": str(sum(int(r["net"]["points"]) for r in done))}
        gross = {"mean_r": str(sum(int(r["gross"]["points"]) for r in done))}
        return {"trades": len(done), "gross": gross, "net": net}

    value["trades"] |= summed(rows)
    if states is not None:
        group = value["context"]["layers"][0]["groups"]["match"]
        mine = summed([r for r, state in zip(rows, states, strict=True) if state == "match"])
        group |= {**mine, "net": in_r(met or AROUND)["net"] | {"mean_r": mine["net"]["mean_r"]}}
    return save(store, value, number, number, evidence=evidence)


def total(store):
    return trials.Attempts(store).summary()["total"]


ROWS = [trade(10), trade(20, points=-50, net=-53), trade(30, reason="spread")]


def test_the_same_trades_are_one_variant_and_one_check_of_each_period(store):
    traded(store, 1, ROWS)
    # Another candidate, reason of an entry without a trade, order, doubt and random entries.
    other = [trade(30, reason="past_stop"), trade(20, points=-50, net=-53, cause="gap", random=1)]
    traded(store, 2, [*other, trade(10, random=2)], plan=THREE)
    assert total(store) == counts(1, 1, above=1, unreadable=0)
    traded(store, 3, ROWS, BELOW, **Y2024)
    traded(store, 4, ROWS, BELOW, plan=THREE, **Y2024)
    assert total(store) == counts(1, 2, above=1, below=1, unreadable=0)
    # The newest result of any of them stands for the check.
    traded(store, 5, ROWS, AROUND)
    summary = trials.Attempts(store).summary()
    assert summary["total"] == counts(1, 2, below=1, includes=1, unreadable=0)
    assert {r["setup"]: r["variants"] for r in summary["setups"] if r["checks"]} == {SWEEP: 1}


@pytest.mark.parametrize(
    "changes",
    [
        {"stop": 101},
        {"target": 301},
        # The same sums hide a different trade: only the trades themselves tell.
        {"at": 11},
    ],
)
def test_one_different_trade_makes_another_variant(store, changes):
    at = changes.pop("at", 10)
    traded(store, 1, ROWS)
    traded(store, 2, [trade(at, **changes), *ROWS[1:]], plan=THREE)
    assert total(store) == counts(2, 2, above=2, unreadable=0)


def test_different_trades_on_any_common_period_make_another_variant(store):
    traded(store, 1, ROWS)
    traded(store, 2, ROWS, plan=THREE)
    traded(store, 3, ROWS, **Y2024)
    assert total(store) == counts(1, 2, above=2, unreadable=0)
    traded(store, 4, ROWS[:1], plan=THREE, **Y2024)
    assert total(store) == counts(2, 4, above=4, unreadable=0)


def test_no_trades_another_side_and_a_run_without_a_plan_have_no_twin(store):
    nothing = [trade(30, reason="spread")]
    traded(store, 1, nothing)
    traded(store, 2, nothing, plan=THREE)
    assert total(store)["variants"] == 2
    traded(store, 3, ROWS)
    traded(store, 4, ROWS, plan=THREE, direction="short")
    traded(store, 5, ROWS, plan=THREE, symbol="GBPUSD")
    save(store, saved_value(ABOVE, setup=SWEEP), 6, 6)
    assert total(store)["variants"] == 5


def test_a_variant_never_joins_two_that_disagree(store):
    third = {**TWO, "parameters": {"multiple": 4}}
    traded(store, 1, ROWS)
    traded(store, 2, ROWS, **Y2024)
    traded(store, 3, ROWS, plan=THREE)
    traded(store, 4, ROWS, plan=THREE, **Y2023)
    # It agrees with the second on 2023, but the first had other trades in 2024.
    traded(store, 5, ROWS[:1], plan=third, **Y2024)
    traded(store, 6, ROWS, plan=third, **Y2023)
    assert total(store) == counts(2, 5, above=5, unreadable=0)


def test_groups_of_layers_are_not_doubled_either(store):
    states = ["match", "other", "unknown"]
    traded(store, 1, ROWS, ABOVE, states=states, met=BELOW)
    assert total(store) == counts(2, 2, above=1, below=1, unreadable=0)
    traded(store, 2, ROWS, ABOVE, plan=THREE, states=states, met=BELOW)
    assert total(store) == counts(2, 2, above=1, below=1, unreadable=0)
    # The same trades in all, but the layer met another one of them.
    fourth = {**TWO, "parameters": {"multiple": 4}}
    traded(store, 3, ROWS, ABOVE, plan=fourth, states=["other", "match", "match"], met=BELOW)
    assert total(store) == counts(3, 3, above=1, below=2, unreadable=0)


def test_trades_that_cannot_be_read_have_no_twin(store):
    first = traded(store, 1, ROWS)
    traded(store, 2, ROWS, plan=THREE)
    path = store.root / "hypotheses" / first / history.TRADES_FILE
    path.write_bytes(path.read_bytes()[:-9])
    assert total(store) == counts(2, 2, above=2, unreadable=0)
    path.unlink()
    assert total(store) == counts(2, 2, above=2, unreadable=0)


def test_trades_are_read_only_where_the_saved_numbers_agree_and_once(store, monkeypatch):
    for number, plan in enumerate((TWO, THREE), 1):
        traded(store, number, ROWS, plan=plan)
    traded(store, 3, ROWS[:1], plan={**TWO, "parameters": {"multiple": 4}})
    attempts = trials.Attempts(store)
    before = attempts.summary()
    assert len(attempts.trades) == 2
    monkeypatch.setattr(trials, "prints", lambda *_: pytest.fail("trades are read once"))
    assert attempts.summary() == before


def test_the_final_check_of_a_twin_is_the_check_of_both(store):
    traded(store, 1, ROWS)
    traded(store, 2, ROWS, plan=THREE)
    alone = traded(store, 3, ROWS[:1], plan={**TWO, "parameters": {"multiple": 4}})
    final = {**FINAL, "final_of": ORIGIN_RUN}
    seen = traded(store, 4, ROWS[1:], **final)
    jobs = HypothesisJobs(store)
    try:
        wanted = {run: trials.Attempt.of(jobs.read(run)) for run, _ in jobs.attempts.saved()}
        for run, shown in wanted.items():
            expected = None if run == alone else seen
            assert jobs.attempts.final_run(shown) == expected
    finally:
        jobs.close()
