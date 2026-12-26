"""The page of all runs: a filter only leaves rows out, and its numbers are the rows themselves."""

from collections import Counter
from itertools import product
from random import Random

from fastapi.testclient import TestClient
import pytest

from liqva.api import ORIGIN, create_app
from liqva.domain.setups import DEFAULT, SETUPS
from tests.integration.saved_hypotheses import interval, planned_value, save, saved_value
from tests.integration.test_api import TOKEN, login

BASE = "/api/v2/research/hypotheses"
SWEEP, LONG_SWEEP = "swing-sweep-reclaim-v1", "swing-sweep-reclaim-v2"
LONG_FVG, GONE = "fvg-retest-rejection-swing-v2", "old-idea-v1"
PLAN = {"id": "risk-multiple-v1", "parameters": {"multiple": 2}}
SOME = interval("-1.0", "1.0")


@pytest.fixture
def http(tmp_path):
    with TestClient(create_app(tmp_path / "owner", [], TOKEN), base_url=ORIGIN) as client:
        login(client)
        yield client


def store_of(http):
    return http.app.state.hypothesis_jobs.store


def put(http, value, created, number):
    return save(store_of(http), value, created, number)


def one(setup, symbol, planned):
    if planned:
        return planned_value(SOME, PLAN, setup=setup, symbol=symbol)
    value = saved_value(SOME, symbol=symbol, setup=None if setup == GONE else setup)
    if setup == GONE:  # Saved by a version that still had it.
        value["request"]["setup"], value["spec_id"] = GONE, "hypothesis-spec_" + "4" * 64
    return value


def mixed(http, seed=0, size=60):
    """Runs of every kind, many of them saved in one microsecond; what each of them is, by its id."""
    rng, truth = Random(seed), {}
    kinds = [(None, False), (DEFAULT, False), (SWEEP, False), (GONE, False)]
    kinds += [(name, planned) for name in (LONG_SWEEP, LONG_FVG) for planned in (True, False)]
    for number in rng.sample(range(1, 1000), size):
        (setup, planned), symbol = rng.choice(kinds), rng.choice(["EURUSD", "GBPUSD"])
        created = rng.randrange(6)
        run = put(http, one(setup, symbol, planned), created, number)
        what = (setup or DEFAULT, symbol, "r" if planned else "other")
        if rng.random() < 0.15:
            name = rng.choice(["result.json", "manifest.json"])
            (store_of(http).root / "hypotheses" / run / name).unlink()
            what = (None, None, "damaged")
        truth[run] = (created, what)
    return truth


def page(http, **query):
    asked = {key: value for key, value in query.items() if value is not None}
    answer = http.get(BASE + "/history", params=asked)
    assert answer.status_code == 200, answer.text
    return answer.json()["data"]


def walk(http, limit=100, **query):
    """Every row of every page, without a look at anything but the cursor."""
    rows, after = [], None
    while True:
        found = page(http, limit=limit, after=after, **query)
        rows += found["runs"]
        after = found["next_after"]
        if after is None:
            return rows
        assert len(found["runs"]) == limit and after == rows[-1]["id"]


def groups(http, **query):
    answer = http.get(
        BASE + "/history-groups", params={k: v for k, v in query.items() if v is not None}
    )
    assert answer.status_code == 200, answer.text
    return answer.json()["data"]


SETUP_CHOICES = (None, DEFAULT, SWEEP, LONG_SWEEP, LONG_FVG, GONE, "nobody-has-it-v1")
SYMBOL_CHOICES = (None, "EURUSD", "GBPUSD", "USDJPY")
RESULTS = (None, "r", "other", "damaged")


def test_pages_of_every_filter_are_the_whole_list_filtered_apart(http):
    truth = mixed(http)
    whole = walk(http)
    order = sorted(truth, key=lambda run: (truth[run][0], run), reverse=True)
    assert [row["id"] for row in whole] == order
    kinds = Counter(what[2] for _, what in truth.values())
    assert all(kinds[name] > 3 for name in ("r", "other", "damaged"))
    for asked in product(SETUP_CHOICES, SYMBOL_CHOICES, RESULTS):
        expected = [
            row
            for row in whole
            if all(want in (None, got) for want, got in zip(asked, truth[row["id"]][1]))
        ]
        query = dict(zip(("setup", "symbol", "result"), asked))
        for limit in (1, 7, 100) if None in asked else (3,):
            assert walk(http, limit, **query) == expected, (asked, limit)


def test_the_numbers_are_the_rows_of_all_pages(http):
    truth = mixed(http, seed=1)
    kinds = [what for _, what in truth.values()]
    listed = {what[0] for what in kinds} - {None}
    for setup, symbol in product(SETUP_CHOICES, SYMBOL_CHOICES):
        found = groups(http, setup=setup, symbol=symbol)
        # What may be chosen does not depend on what is chosen.
        assert found["setups"] == [key for key in (*SETUPS, GONE) if key in listed]
        assert found["symbols"] == ["EURUSD", "GBPUSD"]
        assert found["counts"] == {
            **{
                name: len(walk(http, 7, setup=setup, symbol=symbol, result=name))
                for name in ("r", "other")
            },
            "damaged": len(walk(http, 7, result="damaged")),
        }
    assert sum(groups(http)["counts"].values()) == len(truth)


def test_a_page_ends_exactly_with_the_last_row(http):
    for number in range(1, 5):
        put(http, one(LONG_SWEEP, "EURUSD", True), 5, number)
        put(http, one(SWEEP, "EURUSD", False), 5, number + 10)
    first = page(http, result="r", limit=2)
    second = page(http, result="r", limit=2, after=first["next_after"])
    assert len(first["runs"]) == len(second["runs"]) == 2 and second["next_after"] is None
    # A cursor is a place in the whole list, so a run that the filter leaves out is one too.
    assert page(http, result="r", after=page(http, limit=1)["next_after"])["runs"] == (
        first["runs"] + second["runs"]
    )


def test_a_run_saved_between_two_pages_moves_nothing(http):
    for number in range(1, 6):
        put(http, one(LONG_SWEEP, "EURUSD", True), number, number)
    before = walk(http, result="r")
    first = page(http, result="r", limit=2)
    new = put(http, one(LONG_SWEEP, "EURUSD", True), 9, 9)
    rest = walk(http, 2, result="r")
    assert [row["id"] for row in rest] == [new, *(row["id"] for row in before)]
    second = page(http, result="r", limit=2, after=first["next_after"])
    third = page(http, result="r", limit=2, after=second["next_after"])
    assert first["runs"] + second["runs"] + third["runs"] == before
    assert groups(http)["counts"] == {"r": 6, "other": 0, "damaged": 0}


def test_a_file_damaged_after_it_was_read_stays_in_its_group_without_numbers(http):
    run = put(http, one(LONG_SWEEP, "EURUSD", True), 1, 1)
    put(http, one(LONG_SWEEP, "EURUSD", True), 2, 2)
    assert groups(http)["counts"]["r"] == 2
    (store_of(http).root / "hypotheses" / run / "result.json").unlink()
    rows = walk(http, result="r")
    assert len(rows) == groups(http)["counts"]["r"] == 2
    assert rows[1]["id"] == run and rows[1]["symbol"] is None


def test_what_the_filter_refuses(http):
    assert groups(http) == {
        "setups": [],
        "symbols": [],
        "counts": {"r": 0, "other": 0, "damaged": 0},
    }
    put(http, one(SWEEP, "EURUSD", False), 1, 1)
    for path in ("/history?result=best", "/history?result=", "/history?sort=r"):
        assert http.get(BASE + path).status_code == 422, path
    for path in ("/history-groups?result=r", "/history-groups?limit=1"):
        assert http.get(BASE + path).status_code == 422, path
    unknown = {"after": "10000000-0000-4000-8000-000000000099", "result": "r"}
    answer = http.get(BASE + "/history", params=unknown)
    assert (answer.status_code, answer.json()["error"]["code"]) == (400, "invalid_cursor")
    assert page(http, setup="nobody-has-it-v1") == {"runs": [], "next_after": None}
    http.cookies.clear()
    assert http.get(BASE + "/history-groups").status_code == 401
