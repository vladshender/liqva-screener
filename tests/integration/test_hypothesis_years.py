"""Several years in one run: every year is the ordinary run, and the total is made of all of them."""

import gzip
import json
from statistics import quantiles

import pytest

from liqva import fx_m1, fx_study
from liqva.domain.v2 import TimeRange
from liqva.hypothesis_history import year_file
from liqva.hypothesis_run import DAY, HypothesisRequest, compute
from liqva.hypothesis_years import YearsCoverageError, compute_years
from liqva.study_worker import encoded
from tests.integration import short_years
from tests.integration.short_years import body, ingest, request, short_year
from tests.unit.test_fx_m1 import EURUSD

YEARS = [2019, 2021, 2022]
OTHER = "Other-Server"


@pytest.fixture(scope="module")
def servers(tmp_path_factory):
    """Two servers of one pair, with their own time zones, week openings and prices."""
    tmp = tmp_path_factory.mktemp("years")
    root = tmp / "fx-m1"
    with pytest.MonkeyPatch.context() as patch:
        short_years.cut(patch)
        patch.setitem(
            fx_m1.SERVERS, OTHER, fx_m1.Server("America/New_York", "market", True, "test")
        )
        other = fx_m1.Profile.mt5("EURUSD", OTHER)
        for profile in (EURUSD, other):
            ingest(root, tmp, profile, map(short_year, YEARS))
        yield root, {EURUSD.server: EURUSD, OTHER: other}


def ordinary(values, year):
    period = short_year(year)
    rest = {key: item for key, item in values.items() if key != "years"}
    return HypothesisRequest.model_validate(
        {**rest, "start_us": str(period.start_us), "end_us": str(period.end_us)}
    )


PERIOD_KEYS = ("summary", "comparison", "censored", "events_sha256", "event_count")


@pytest.mark.parametrize(
    "server,options",
    [
        (EURUSD.server, {}),
        (EURUSD.server, {"setup": None, "direction": "short", "zone_tf_s": 3600}),
        (OTHER, {"parameters": {"target_bars": 40}}),
        (OTHER, {"setup": None}),
        (EURUSD.server, {"zone_tf_s": 14400, "observation_tf_s": 900}),
    ],
)
def test_every_year_is_the_ordinary_run_and_the_total_is_their_sum(
    servers, tmp_path, server, options
):
    root, profiles = servers
    values = body(root, profiles[server], YEARS, **options)
    out = tmp_path / "years"
    out.mkdir()
    detail = compute_years(root, HypothesisRequest.model_validate(values), out)
    assert sorted(p.name for p in out.iterdir()) == sorted(["result.json", *map(year_file, YEARS)])
    assert json.loads((out / "result.json").read_bytes()) == json.loads(encoded(detail))
    assert not {"events", "events_sha256", "censored"} & set(detail)

    events, elapsed, step = [], [], values.get("observation_tf_s", 300) * 1_000_000
    for year, row in zip(YEARS, detail["years"], strict=True):
        alone = tmp_path / str(year)
        alone.mkdir()
        single = compute(root, ordinary(values, year), alone)
        assert (row["year"], row["start_us"], row["end_us"]) == (
            year,
            single["request"]["start_us"],
            single["request"]["end_us"],
        )
        assert {key: row[key] for key in PERIOD_KEYS} == {key: single[key] for key in PERIOD_KEYS}
        assert row["grids"] == single["source"]["grids"]
        assert detail["source"]["dataset"] == single["source"]["dataset"]
        for key in ("spec", "spec_id", "source_id"):
            assert detail[key] == single[key]
        lines = gzip.decompress((out / year_file(year)).read_bytes())
        assert lines == (alone / "events.jsonl").read_bytes()
        found = [json.loads(line) for line in lines.splitlines()]
        assert found and row["comparison"]["entries"] > 0
        events += found
        starts = {}
        for event in found:
            if event["state"] == "tracking":
                starts[event["candidate"]] = -(-int(event["decision_us"]) // step)
            elif event["state"] == "reached":
                done = int(event["event_time_us"]) // step + 1
                elapsed.append(done - starts[event["candidate"]])

    summary, comparison = detail["summary"], detail["comparison"]
    rows = [row["summary"] for row in detail["years"]]
    assert detail["event_count"] == len(events)
    assert summary["candidates"] == sum(event["previous"] is None for event in events)
    for state, count in summary["terminal"].items():
        if state != "censored":
            assert count == sum(event["state"] == state for event in events)
        assert count == sum(row["terminal"][state] for row in rows)
        assert summary["terminal_share"][state] == {
            "numerator": count,
            "denominator": summary["candidates"],
        }
    for name in ("reached_state", "censored_phase"):
        assert summary[name] == {k: sum(row[name][k] for row in rows) for k in summary[name]}
    bars = summary["bars_to_target"]
    assert bars["observations"] == len(elapsed) == summary["terminal"]["reached"]
    edges = quantiles(elapsed, n=4, method="inclusive")
    assert [float(bars[key]) for key in ("p25", "median", "p75")] == edges
    parts = [row["comparison"] for row in detail["years"]]
    for name in ("entries", "compared", "days"):
        assert comparison[name] == sum(part[name] for part in parts)
    for group in ("setup", "random"):
        for state, count in comparison[group]["terminal"].items():
            assert count == sum(part[group]["terminal"][state] for part in parts)


def test_one_chosen_year_has_the_same_shares_and_difference(servers, tmp_path):
    root, _ = servers
    detail = compute_years(root, request(root, EURUSD, [2021]), tmp_path)
    [row] = detail["years"]
    assert detail["summary"] == row["summary"]
    edges = {"difference_ci_low_pp", "difference_ci_high_pp"}
    total, year = detail["comparison"], row["comparison"]
    assert {k: v for k, v in total.items() if k not in edges} == {
        k: v for k, v in year.items() if k not in edges
    }


def test_the_same_request_gives_the_same_bytes(servers, tmp_path):
    root, _ = servers
    req = request(root, EURUSD, [2019, 2022])
    for name, chunk in (("a", 28 * DAY), ("b", 3 * DAY)):
        (tmp_path / name).mkdir()
        compute_years(root, req, tmp_path / name, chunk_us=chunk)
    for file in ("result.json", year_file(2019), year_file(2022)):
        assert (tmp_path / "a" / file).read_bytes() == (tmp_path / "b" / file).read_bytes()


def test_servers_are_never_mixed(servers, tmp_path):
    root, profiles = servers
    totals = {}
    for server, profile in profiles.items():
        (tmp_path / server).mkdir()
        detail = compute_years(root, request(root, profile, [2021]), tmp_path / server)
        assert detail["source"]["dataset"]["series_id"] == profile.series_id
        totals[server] = detail["years"][0]["events_sha256"]
    assert len(set(totals.values())) == 2


def test_every_incomplete_year_is_named_before_anything_is_calculated(tmp_path, monkeypatch):
    short_years.cut(monkeypatch)
    root = tmp_path / "fx-m1"
    ingest(root, tmp_path / "whole", EURUSD, [short_year(2019), short_year(2021)])
    # Half of the days of 2020 are missing, and 2022 stops after its first week.
    ingest(
        root,
        tmp_path / "holes",
        EURUSD,
        [short_year(2020)],
        skip=lambda minute: minute // DAY % 2 == 0,
    )
    start = short_year(2022).start_us
    ingest(root, tmp_path / "part", EURUSD, [TimeRange(start, start + 7 * DAY)])
    monkeypatch.setattr(
        "liqva.hypothesis_years.calculate", lambda *_: pytest.fail("nothing may be calculated")
    )
    out = tmp_path / "out"
    out.mkdir()
    with pytest.raises(YearsCoverageError) as caught:
        compute_years(root, request(root, EURUSD, [2019, 2020, 2021, 2022]), out)
    assert str(caught.value) == "fx_study_insufficient_coverage"
    assert list(caught.value.short) == [2020, 2022]
    for year, share in caught.value.short.items():
        with pytest.raises(fx_study.CoverageError) as single:
            compute(root, ordinary(body(root, EURUSD, [year]), year), None)
        assert single.value.percentage == share < 90
        assert f"{year} ({share}%)" in caught.value.message
    assert "2019" not in caught.value.message and "2021" not in caught.value.message
    evidence = compute_years(root, request(root, EURUSD, [2019, 2021]), None)
    assert [row["year"] for row in evidence["years"]] == [2019, 2021]
