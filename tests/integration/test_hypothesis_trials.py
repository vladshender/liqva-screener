"""An honest count of what the saved runs have tried, and the place of every final check."""

from collections import Counter
from decimal import Decimal
from random import Random
from uuid import UUID

from fastapi.testclient import TestClient
import pytest

from liqva import hypothesis_trials as trials
from liqva.api import ORIGIN, create_app
from liqva.domain.setups import DEFAULT, SETUPS
from liqva.hypothesis_run import HypothesisRequest
from liqva.storage import Store
from tests.integration.saved_hypotheses import interval, save, saved_value, unfinished
from tests.integration.test_api import TOKEN, login

BASE = "/api/v2/research/hypotheses"
SWEEP = "swing-sweep-reclaim-v1"
LONG_FVG, LONG_SWEEP = "fvg-retest-rejection-swing-v2", "swing-sweep-reclaim-v2"
SESSION = "session-sweep-reclaim-v1"
Y2024 = {"start_us": "1704067200000000", "end_us": "1735682400000000"}
FINAL = {"start_us": "1767225600000000", "end_us": "1798754400000000"}
ABOVE, BELOW, AROUND = interval("0.1", "2.0"), interval("-2.0", "-0.1"), interval("-1.0", "1.0")
ORIGIN_RUN = str(UUID(int=1))


@pytest.fixture
def store(tmp_path):
    value = Store(tmp_path / "owner")
    from liqva.services.hypothesis_jobs import HypothesisJobs

    HypothesisJobs(value).close()  # Creates the tables.
    try:
        yield value
    finally:
        value.close()


def counts(variants=0, checks=0, above=0, below=0, includes=0, none=0, finals=0, **extra):
    return {
        "variants": variants,
        "checks": checks,
        "above_zero": above,
        "below_zero": below,
        "includes_zero": includes,
        "no_interval": none,
        "finals": finals,
        **extra,
    }


def test_two_setups_counted_by_hand(store):
    first = {"revision_id": "20000000-0000-4000-8000-000000000000", "manifest_sha256": "1" * 64}
    ticks = {"series_family": "fx-ticks-bid-v1", "series_id": "s2_" + "9" * 64}
    final = {**FINAL, "final_of": ORIGIN_RUN}
    rows = [
        # One variant on 2025: an explicit usual value, a newer revision and ticks repeat it.
        saved_value(ABOVE),
        saved_value(ABOVE, parameters={"return_bars": 48}),
        saved_value(AROUND, **first),
        saved_value(BELOW, **ticks),
        # The same variant on another year is a second check.
        saved_value(ABOVE, **Y2024),
        # Another side, timeframe, parameter and pair: four more variants.
        saved_value(BELOW, direction="short"),
        saved_value(interval(None, None), zone_tf_s=3600),
        # 48 is the usual return for five minutes only, so for an hour it is one more variant.
        saved_value("absent", zone_tf_s=3600, parameters={"return_bars": 48}),
        saved_value(AROUND, symbol="GBPUSD"),
        saved_value(interval("0.000000000000", "3.0"), setup=SWEEP),
        saved_value(interval("-3.0", "0.000000000000"), setup=SWEEP, direction="short"),
        saved_value(interval("0.000000000001", "3.0"), setup=SWEEP, **Y2024),
        saved_value(ABOVE, setup=SWEEP, **final),
        # A new version of the rules is a new variant, with its own usual values.
        saved_value(BELOW, setup=LONG_FVG),
        saved_value(ABOVE, setup=LONG_FVG, parameters={"return_bars": 48}),
    ]
    for number, value in enumerate(rows, 1):
        save(store, value, number, number)
    for state in ("failed", "cancelled", "interrupted", "running"):
        unfinished(store, state, 99)
    damaged = save(store, saved_value(ABOVE, direction="short", **Y2024), 100, 100)
    path = store.root / "hypotheses" / damaged / "result.json"
    path.write_bytes(path.read_bytes().replace(b"0.1", b"9.1"))
    assert trials.Attempts(store).summary() == {
        "setups": [
            {"setup": DEFAULT, **counts(5, 6, above=1, below=2, includes=1, none=2)},
            {"setup": SWEEP, **counts(2, 3, above=1, includes=2, finals=1)},
            {"setup": LONG_FVG, **counts(1, 1, above=1)},
            {"setup": LONG_SWEEP, **counts()},
            {"setup": SESSION, **counts()},
        ],
        "total": counts(8, 10, above=3, below=2, includes=3, none=2, finals=1, unreadable=1),
    }


def test_nothing_tried_and_a_setup_that_is_gone(store):
    attempts = trials.Attempts(store)
    assert attempts.summary() == {
        "setups": [{"setup": key, **counts()} for key in SETUPS],
        "total": counts(unreadable=0),
    }
    value = saved_value(ABOVE)
    value["request"]["setup"], value["spec_id"] = "old-idea-v1", "hypothesis-spec_" + "4" * 64
    save(store, value, 1)
    assert attempts.summary()["setups"][-1] == {
        "setup": "old-idea-v1",
        **counts(1, 1, above=1),
    }
    assert attempts.summary()["total"]["checks"] == 1


def test_a_damaged_repeat_leaves_the_result_before_it(store):
    save(store, saved_value(ABOVE), 1, 1)
    newest = save(store, saved_value(BELOW), 2, 2)
    (store.root / "hypotheses" / newest / "result.json").unlink()
    total = trials.Attempts(store).summary()["total"]
    assert total == counts(1, 1, above=1, unreadable=1)


def plain_count(rows, setup=None):
    """The same rules once more, straight from the requests and without the application's code."""
    newest, finals, unreadable = {}, 0, 0
    for created, number, request, symbol, comparison, damaged in rows:
        name = request.get("setup") or DEFAULT
        if damaged:
            unreadable += 1
            continue
        if setup is not None and name != setup:
            continue
        if request.get("final_of"):
            finals += 1
            continue
        tf, given = request["zone_tf_s"], request["parameters"]
        usual = {
            DEFAULT: {"return_bars": 48 if tf == 300 else 288, "target_bars": 96},
            SWEEP: {"reclaim_bars": 3 if tf == 300 else 12, "target_bars": 96},
        }[name]
        rules = {key: usual[key] if given.get(key) is None else given[key] for key in usual}
        variant = (name, symbol, request["direction"], tf, *sorted(rules.items()))
        check = (variant, request["start_us"], request["end_us"])
        if check not in newest or newest[check][:2] < (created, number):
            newest[check] = (created, number, comparison)
    signs = Counter()
    for *_, comparison in newest.values():
        if comparison == "absent" or comparison["difference_ci_low_pp"] is None:
            signs["none"] += 1
            continue
        low, high = (Decimal(comparison[f"difference_ci_{e}_pp"]) for e in ("low", "high"))
        signs["above" if low > 0 else "below" if high < 0 else "includes"] += 1
    result = counts(len({c[0] for c in newest}), len(newest), finals=finals, **signs)
    return result if setup else {**result, "unreadable": unreadable}


@pytest.mark.parametrize("seed", range(4))
def test_random_histories_agree_with_a_plain_recount(store, seed):
    rng, rows = Random(seed), []
    edges = ["-2.0", "-0.000000000001", "0.000000000000", "0.000000000001", "2.0"]
    for number in rng.sample(range(1, 1000), 90):
        name = rng.choice([None, DEFAULT, SWEEP])
        window = "reclaim_bars" if name == SWEEP else "return_bars"
        given = {window: rng.choice([None, 3, 12, 48, 288]), "target_bars": rng.choice([96, 48])}
        request = {
            "setup": name,
            "direction": rng.choice(["long", "short"]),
            "zone_tf_s": rng.choice([300, 3600]),
            "parameters": {key: item for key, item in given.items() if item is not None},
            "series_family": rng.choice(["fx-m1-bid-v1", "fx-ticks-bid-v1"]),
            "manifest_sha256": rng.choice("0123") * 64,
            **rng.choice([Y2024, {}]),
        }
        if rng.random() < 0.15:
            request.update(FINAL, final_of=ORIGIN_RUN)
        low, high = sorted(rng.sample(edges, 2), key=Decimal)
        comparison = rng.choice([interval(low, high)] * 4 + [interval(None, None), "absent"])
        symbol, created = rng.choice(["EURUSD", "GBPUSD"]), rng.randrange(30)
        value = saved_value(comparison, symbol=symbol, **request)
        run = save(store, value, created, number)
        damaged = rng.random() < 0.1
        if damaged:
            (
                store.root / "hypotheses" / run / rng.choice(["result.json", "manifest.json"])
            ).unlink()
        full = {**value["request"], "setup": name}
        rows.append((created, number, full, symbol, comparison, damaged))
    summary = trials.Attempts(store).summary()
    assert summary["total"] == plain_count(rows)
    assert {row.pop("setup"): row for row in summary["setups"]} == {
        key: plain_count(rows, key) for key in SETUPS
    }
    for row in (summary["total"], *summary["setups"]):
        assert sum(row[name] for name in trials.INTERVALS) == row["checks"]


def test_every_final_check_keeps_its_place_in_its_setup(store):
    app_store = store.root
    final = {**FINAL, "final_of": ORIGIN_RUN}
    save(store, saved_value(ABOVE), 1, 1)
    second = save(store, saved_value(ABOVE, **final), 50, 7)
    # Saved in the same microsecond: the id decides.
    first = save(store, saved_value(ABOVE, **{**final, "direction": "short"}), 50, 6)
    other = save(store, saved_value(ABOVE, setup=SWEEP, **final), 60, 8)
    unfinished(store, "failed", 40)

    def ranks(http):
        answers = [http.get(f"{BASE}/history/{run}").json()["data"] for run in runs]
        return [answer["final_rank"] for answer in answers]

    def http():
        return TestClient(create_app(app_store, [], TOKEN), base_url=ORIGIN)

    runs = [first, second, other]
    store.close()
    with http() as client:
        assert client.get(BASE + "/trials").status_code == 401
        login(client)
        assert ranks(client) == [1, 2, 1]
        plain = client.get(f"{BASE}/history/{ORIGIN_RUN}").json()["data"]
        assert plain == saved_value(ABOVE)
        assert client.get(BASE + "/trials?x=1").status_code == 422
        total = client.get(BASE + "/trials").json()["data"]["total"]
        assert total == counts(1, 1, above=1, finals=3, unreadable=0)
    again = Store(app_store)
    # Another pair and timeframe continue the same line and move nobody.
    later = save(again, saved_value(ABOVE, symbol="GBPUSD", zone_tf_s=3600, **final), 70, 9)
    again.close()
    runs.append(later)
    with http() as client:
        login(client)
        assert ranks(client) == [1, 2, 1, 3]
    # The year was seen even if the first result is damaged now.
    for name in ("result.json", "manifest.json"):
        (app_store / "hypotheses" / first / name).unlink()
    runs.remove(first)
    with http() as client:
        login(client)
        assert ranks(client) == [2, 1, 3]
        assert client.get(BASE + "/trials").json()["data"]["total"]["unreadable"] == 1


def test_the_rank_is_never_written_into_the_saved_file(store):
    run = save(store, saved_value(ABOVE, **{**FINAL, "final_of": ORIGIN_RUN}), 1)
    assert b"final_rank" not in (store.root / "hypotheses" / run / "result.json").read_bytes()
    assert trials.Attempts(store).final_rank(run, DEFAULT) == 1


def test_a_read_file_is_not_opened_again(store, monkeypatch):
    save(store, saved_value(ABOVE), 1)
    attempts = trials.Attempts(store)
    before = attempts.summary()

    def opened(*_args):
        pytest.fail("a verified result is read once")

    monkeypatch.setattr(trials.history, "contained_open", opened)
    assert attempts.summary() == before


def test_variant_identity_is_the_resolved_spec():
    usual = HypothesisRequest.model_validate(saved_value(None)["request"])
    named = usual.model_copy(update={"parameters": type(usual.parameters)(return_bars=48)})
    assert usual.spec().spec_id == named.spec().spec_id
