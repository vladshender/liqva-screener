"""The same bars give the same random entries and numbers, whatever else has been imported."""

import json

from fastapi.testclient import TestClient
import pytest

from liqva.api import ORIGIN, create_app
from liqva.domain import hypothesis_comparison
from liqva.domain.v2 import TimeRange
from liqva.hypothesis_run import DAY, HypothesisRequest, compute
from liqva.hypothesis_years import compute_years
from liqva.services.hypothesis_jobs import HypothesisJobs
from liqva.storage import Store
from liqva.study_worker import encoded
from tests.integration import short_years
from tests.integration.saved_hypotheses import save, saved_value
from tests.integration.short_years import body, ingest, short_year
from tests.integration.test_api import TOKEN, login
from tests.unit.test_fx_m1 import EURUSD, us

BASE = "/api/v2/research/hypotheses"
YEARS = [2019, 2021]
# Six weeks that begin on a Monday: enough days for an interval of its own.
LONG = TimeRange(us(2021, 2, 1), us(2021, 3, 13))


@pytest.fixture
def root(tmp_path, monkeypatch):
    short_years.cut(monkeypatch)
    ingest(tmp_path / "fx-m1", tmp_path, EURUSD, [short_year(2019), LONG])
    return tmp_path / "fx-m1"


def calculated(root, out, years=None, period=LONG):
    """A run on the newest revision, with the random candles of every entry as their starts."""
    out.mkdir()
    values = body(root, EURUSD, YEARS)
    if years is None:
        del values["years"]
        values.update(start_us=str(period.start_us), end_us=str(period.end_us))
    original, sets = hypothesis_comparison.random_candles, {}

    def record(identity, bar_us, pool, *rest):
        found, starts = original(identity, bar_us, pool, *rest), {i: at for at, i in pool.items()}
        sets[bar_us] = [starts[i] for i in found]
        return found

    with pytest.MonkeyPatch.context() as patch:
        patch.setattr(hypothesis_comparison, "random_candles", record)
        run = compute if years is None else compute_years
        return run(root, HypothesisRequest.model_validate(values), out), sets


def numbers(part):
    return encoded({key: part[key] for key in ("summary", "comparison")})


def test_another_imported_year_changes_no_number(root, tmp_path):
    single, _ = calculated(root, tmp_path / "single")
    several, _ = calculated(root, tmp_path / "several", YEARS)
    ingest(root, tmp_path / "more", EURUSD, [short_year(2015)])
    single_after, _ = calculated(root, tmp_path / "single-after")
    several_after, _ = calculated(root, tmp_path / "several-after", YEARS)
    for before, after in ((single, single_after), (several, several_after)):
        # The revision really is another one, and the candidates are named after it.
        assert before["request"]["revision_id"] != after["request"]["revision_id"]
        assert before["source_id"] != after["source_id"]
        assert numbers(before) == numbers(after)
        assert before["comparison"]["difference_ci_low_pp"] is not None
    for before, after in zip(several["years"], several_after["years"], strict=True):
        assert numbers(before) == numbers(after)


def test_the_days_before_a_period_leave_the_other_entries_their_candles(tmp_path):
    root, start = tmp_path / "fx-m1", us(2021, 2, 3)
    period = TimeRange(start, us(2021, 2, 20))
    ingest(root, tmp_path, EURUSD, [period])
    before, sets = calculated(root, tmp_path / "before", period=period)
    # Now the period has its two days of warm-up.
    ingest(root, tmp_path / "more", EURUSD, [TimeRange(us(2021, 2, 1), start)])
    after, later = calculated(root, tmp_path / "after", period=period)
    assert before["summary"] != after["summary"]  # The first cases may honestly differ.
    shared = sets.keys() & later.keys()
    assert len(shared) > 100 and all(sets[entry] == later[entry] for entry in shared)
    different = sets.keys() ^ later.keys()
    assert all(entry < start + DAY for entry in different)


def test_a_run_saved_with_twenty_candles_opens_with_its_own_numbers(tmp_path):
    old = {
        "profile": "same-hour-20-paired-day-bootstrap-2000-p2.5-p97.5-min30-v1",
        "random_per_entry": 20,
        "compared": 40,
        "random": {"reached_share": {"numerator": 401, "denominator": 800}},
        "difference_pp": "2.375000000000",
        "difference_ci_low_pp": "0.125000000000",
        "difference_ci_high_pp": "4.625000000000",
    }
    store = Store(tmp_path / "owner")
    HypothesisJobs(store).close()  # Creates the tables.
    value = saved_value(old)
    run = save(store, value, 1)
    path = store.root / "hypotheses" / run / "result.json"
    data = path.read_bytes()
    store.close()
    with TestClient(create_app(store.root, [], TOKEN), base_url=ORIGIN) as http:
        login(http)
        [row] = http.get(BASE + "/history").json()["data"]["runs"]
        assert row["comparison"] == {k: old[k] for k in row["comparison"]}
        assert len(row["comparison"]) == 4
        assert http.get(BASE + "/trials").json()["data"]["total"]["above_zero"] == 1
        assert http.get(f"{BASE}/history/{run}").json()["data"]["comparison"] == old
    assert path.read_bytes() == data and json.loads(data)["comparison"] == old
