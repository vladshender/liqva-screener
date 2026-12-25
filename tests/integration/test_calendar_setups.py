"""Setups of days, weeks and months: a recount of minutes, years, imports and the future."""

from collections import Counter
from decimal import Decimal
from random import Random

import pytest

from liqva import fx_m1, fx_study, fx_ticks, hypothesis_life, hypothesis_run
from liqva.domain.setups.base import ALL_PAIRS, CandlePrices
from liqva.domain.v2 import TimeRange
from liqva.hypothesis_run import HypothesisRequest, compute
from liqva.hypothesis_years import compute_years
from liqva.services.hypothesis_jobs import step_seconds
from tests.integration.long_market import (
    FVG,
    HOUR,
    SWEEP,
    candles,
    evaluated,
    export,
    normalized,
    reference,
    reference_rows,
    request,
    store,
    tuned,
    wall,
)
from tests.integration.short_years import PINNED
from tests.integration.test_long_life import lines
from tests.unit.long_life_reference import DAY, MONTH, WEEK
from tests.unit.test_fx_m1 import EURUSD, MIN, us, write

DAY_US = DAY * 1_000_000
# September has a hole. The clocks change on 3 November and 9 March; August, November and
# February ended without trading.
START, END = us(2024, 8, 31, 21), us(2025, 5, 9, 21)
HOLE = TimeRange(us(2024, 9, 10, 23, 40), us(2024, 9, 11, 6, 20))


# Where the market drifts, in points of four minutes. A month that is the lowest of three, a gap
# between months above it, and a fall that comes back to both.
TIDES = [
    (us(2024, 10, 1), 0),
    (us(2024, 11, 14), -1),
    (us(2025, 2, 1), 1),
    (us(2025, 3, 6), -3),
    (END, 0),
]


def tide(minute):
    if minute % (4 * MIN):
        return 0
    wave = 2 if (minute - START) // (3 * DAY_US) % 2 else -2
    return wave + next((slope for end, slope in TIDES if minute < end), 0)


def missing():
    rng, gone = Random(20261224), set()
    days = (END - START) // DAY_US
    # Short silence, one or two long gaps that a day may have, and those that spoil it.
    for length, count in ((3, 150), (6, 60), (8, 16), (14, 4), (45, 2)):
        for _ in range(count):
            at = START + rng.randrange(days) * DAY_US + rng.randrange(8 * HOUR, 22 * HOUR, MIN)
            gone |= set(range(at, at + length * MIN, MIN))
    for _ in range(60):  # Late openings and early ends of a trading day.
        at = START + rng.randrange(days) * DAY_US + rng.randrange(-14, 6) * MIN
        gone |= set(range(at, at + rng.randrange(3, 16) * MIN, MIN))
    # March loses more than any month may.
    gone |= set(range(us(2025, 3, 18, 8), us(2025, 3, 18, 12), MIN))
    return gone


@pytest.fixture(scope="module")
def exported():
    """The lines of one export; a part of them is an export too."""
    return export(TimeRange(START, END), 3, missing(), drift=tide).split(b"\r\n")


def part(exported, start, end):
    header, *body = exported
    first, last = wall(start), wall(end)
    found = [r for r in body if r and first <= r[:16] < last]
    return b"\r\n".join([header, *found]) + b"\r\n"


@pytest.fixture(scope="module")
def market(tmp_path_factory, exported):
    files = part(exported, START, HOLE.start_us), part(exported, HOLE.end_us, END)
    return store(tmp_path_factory.mktemp("calendar"), *files)


# Setup, entry, the days that the recount looks at, and the side of each setup.
RECOUNTED = [
    (DAY, 3600, START, us(2025, 4, 11, 21), ("long", "short")),
    (DAY, 300, us(2024, 12, 8, 22), us(2025, 1, 24, 22), ("long", "short")),
    (WEEK, 900, us(2024, 9, 1, 21), us(2025, 3, 28, 21), ("short", "short")),
    (MONTH, 3600, START, END, ("long", "long")),
]


def ordered(events):
    return sorted(events, key=lambda e: (e[0], e[5], e[1] or ""))


@pytest.mark.parametrize("number", range(len(RECOUNTED)))
def test_a_literal_recount_agrees(market, number):
    zone, entry, first, end, sides = RECOUNTED[number]
    grids = {}
    for setup, direction in zip((FVG, SWEEP), sides):
        req = request(market, zone, entry, first, end, setup=setup, direction=direction)
        spec = tuned(req.spec())
        at, _ = evaluated(market, req, first, spec)
        if direction not in grids:
            grids[direction] = reference_rows(market, req, first)
        rows, zones = grids[direction]
        full = at(end)
        releases = sorted({row.release for part in (rows, zones) for row in part})
        for moment in [releases[len(releases) * part // 3 - 1] for part in (1, 2)] + [end]:
            partial = at(moment)
            events, pending, met = normalized(partial, direction)
            expected = reference(rows, zones, spec, moment)
            assert ordered(events) == ordered(expected.events)
            assert pending == expected.pending
            assert met == {name: minutes for name, minutes in expected.met.items() if minutes}
            assert partial.events == tuple(e for e in full.events if e.decision_us <= moment)
        # Every pair has seen an entry, or at least the step before it.
        seen = {event.state for event in full.events}
        assert "tracking" in seen or (zone, setup) == (MONTH, FVG) and "await_rejection" in seen
    kinds = Counter(row.kind for row in zones)
    assert min(kinds["quoted"], kinds["gap"]) > 0
    assert (kinds["not_loaded"] > 0) == (first < HOLE.start_us)
    assert (zone, entry) != (DAY, 3600) or any(row.release > row.end for row in zones)
    # The large candles themselves, with the moment when each became known.
    sign = 1 if direction == "long" else -1
    assert [(r.start, r.end, r.release, r.kind, r.close) for r in zones if r.kind != "closed"] == [
        (
            c.start_us,
            c.end_us,
            c.available_at_us,
            c.kind,
            c.prices and sign * int(c.prices.close.scaleb(5)),
        )
        for c in candles(market, req, first)[zone][1]
        if c.kind != "closed"
    ]


def cases(events):
    found = {}
    for event in events:
        found.setdefault(event["candidate"], []).append(event)
    return found


def told(root, directory, req):
    directory.mkdir(parents=True)
    detail = compute(root, req, directory)
    return detail, cases(lines(directory))


# A year in the middle that is shorter than the life of a day, between closures.
YEARS = {
    2023: TimeRange(us(2024, 10, 6), us(2024, 11, 15, 22)),
    2024: TimeRange(us(2024, 11, 17), us(2024, 11, 29, 22)),
    2025: TimeRange(us(2024, 12, 1), us(2025, 1, 31, 22)),
}


@pytest.fixture
def short_years(monkeypatch):
    monkeypatch.setattr(hypothesis_run, "year_range", YEARS.__getitem__)
    monkeypatch.setattr(fx_study, "MIN_COVERAGE", 50)


@pytest.mark.parametrize("setup", [FVG, SWEEP])
def test_a_case_that_waits_for_a_whole_year_is_counted_once(market, tmp_path, short_years, setup):
    wait = "return_bars" if setup == FVG else "sweep_bars"
    parameters = {"swing_left": 1, "swing_right": 1, wait: 40}
    rules = {"setup": setup, "direction": "short", "parameters": parameters}
    edges = YEARS[2023].start_us, YEARS[2025].end_us
    whole = request(market, DAY, 3600, *edges, years=[2023, 2024, 2025], **rules)
    (tmp_path / "years").mkdir()
    total = compute_years(market, whole, tmp_path / "years")
    alone, crossed, last = {}, Counter(), {}
    for year in whole.years:
        detail, paths = told(market, tmp_path / str(year), whole.of_year(year))
        saved = lines(tmp_path / "years", f"events-{year}.jsonl.gz")
        assert cases(saved) == paths
        alone[year] = detail["summary"]
        before = {k for k, p in paths.items() if int(p[0]["decision_us"]) <= YEARS[year].start_us}
        assert len(before) == alone[year]["carried_in"]
        crossed.update(before if year > 2023 else ())
        last |= paths
    assert max(crossed.values()) == 2  # Formed in 2023 and still waiting in 2025.
    assert total["handed_over"] == crossed.total()
    parts = sum(part["candidates"] for part in alone.values())
    assert total["summary"]["candidates"] == parts - crossed.total() == len(last)
    assert total["summary"]["carried_in"] == alone[2023]["carried_in"]
    # One period without edges tells the same, except for trades left open over an edge.
    _, single = told(market, tmp_path / "single", request(market, DAY, 3600, *edges, **rules))
    assert single.keys() == last.keys()
    same = [key for key in single if single[key] == last[key]]
    assert len(single) - len(same) <= 2 and any(crossed[key] == 2 for key in same)


def test_years_with_a_year_between_them_do_not_meet(market, tmp_path, short_years):
    edges = YEARS[2023].start_us, YEARS[2025].end_us
    apart = request(market, DAY, 3600, *edges, years=[2023, 2025], setup=FVG, direction="short")
    total = compute_years(market, apart, tmp_path)
    assert total["handed_over"] == 0 and total["years"][0]["censored"]
    parts = [row["summary"]["candidates"] for row in total["years"]]
    assert total["summary"]["candidates"] == sum(parts)


@pytest.mark.parametrize("setup", [FVG, SWEEP])
@pytest.mark.parametrize("zone", [DAY, WEEK])
def test_a_run_reads_all_the_history_it_needs(market, tmp_path, monkeypatch, zone, setup):
    """Everything since September gives the same cases as the history that a run chose itself."""
    monkeypatch.setattr(fx_study, "MIN_COVERAGE", 50)
    first, end = START if zone == DAY else us(2024, 9, 1, 21), us(2025, 2, 7, 22)
    parameters = {"swing_left": 1, "swing_right": 1}
    if zone == WEEK:
        parameters["return_bars" if setup == FVG else "sweep_bars"] = 8
    starts = [us(2025, 1, 5), us(2025, 1, 14, 9)]
    if zone == DAY:
        starts += [us(2024, 12, 24, 5), us(2025, 1, 21, 22)]
    carried, everything = 0, None
    for start in starts:
        req = request(market, zone, 3600, start, end, setup=setup, parameters=parameters)
        detail, paths = told(market, tmp_path / str(start), req)
        assert detail["history"]["known_from_us"] is None
        assert int(detail["history"]["start_us"]) > first
        everything = everything or evaluated(market, req, first)[0](end)
        mine = hypothesis_life.owned(everything, start)
        assert {c.candidate for c in mine.result.censored} == {
            c["candidate"] for c in detail["censored"]
        }
        expected = [
            (e.candidate, e.state, e.reason, str(e.decision_us), e.target and str(e.target.price))
            for e in mine.result.events
        ]
        assert sorted(map(str, expected)) == sorted(
            str(
                (
                    e["candidate"],
                    e["state"],
                    e["reason"],
                    e["decision_us"],
                    e.get("target") and e["target"]["price"],
                )
            )
            for path in paths.values()
            for e in path
        )
        carried += detail["summary"]["carried_in"]
    assert carried > 0


def test_an_import_older_than_the_history_changes_nothing(exported, tmp_path):
    root = store(tmp_path, part(exported, us(2024, 11, 3, 22), us(2025, 2, 28, 22)))
    found = []
    for number in range(2):
        if number:
            older = part(exported, START, us(2024, 11, 3, 22))
            fx_m1.ingest(root, write(tmp_path, "older.csv", older), EURUSD)
        for setup in (FVG, SWEEP):
            edges = us(2025, 1, 14), us(2025, 2, 28, 22)
            req = request(root, DAY, 3600, *edges, setup=setup)
            detail, paths = told(root, tmp_path / f"{number}-{setup}", req)
            # The keys of the cases name the revision; nothing else may differ.
            keys = ("candidate", "merged_into")
            stories = [
                str([{k: v for k, v in e.items() if k not in keys} for e in path])
                for path in paths.values()
            ]
            kept = {key: detail[key] for key in ("summary", "comparison", "history")}
            found.append((sorted(stories), kept))
    assert found[:2] == found[2:] and found[0][0]
    assert found[0][1]["history"]["known_from_us"] is None


def test_no_later_minute_changes_a_known_candle_or_an_earlier_event(tmp_path):
    """The future is replaced inside a day, near its end and inside the silence over it."""
    loaded = TimeRange(us(2025, 3, 2, 22), us(2025, 3, 21, 21))
    rng, skip = Random(5), set()
    for day in range(5, 20):  # Days that are close to their limit, with silence at the edge.
        noon = us(2025, 3, day, 9 + day % 7)
        skip |= set(range(noon, noon + 7 * MIN, MIN))
        edge = us(2025, 3, day, 22 if day < 9 else 21) - rng.randrange(1, 7) * MIN
        skip |= set(range(edge, edge + rng.randrange(3, 14) * MIN, MIN))
    begins, ends = us(2025, 3, 6), loaded.end_us

    def seen(name, content, until):
        root = store(tmp_path / name, content)
        found = []
        for setup, side in ((FVG, "short"), (SWEEP, "long")):
            req = request(root, DAY, 300, begins, ends, setup=setup, direction=side)
            result = evaluated(root, req, loaded.start_us, tuned(req.spec()))[0](ends)
            events = [e for e in normalized(result, side)[0] if e[5] <= until]
            found.append(events)
        days = candles(root, req, loaded.start_us)[DAY][1]
        return *found, [row for row in days if row.available_at_us <= until]

    whole = export(loaded, seed=6, skip=skip, drift=tide).split(b"\r\n")
    full = seen("full", part(whole, *_edges(loaded)), ends)
    assert any(row.available_at_us > row.end_us for row in full[2])
    moments = [us(2025, 3, 12, 11, 4), us(2025, 3, 14, 20, 50)]
    moments += [us(2025, 3, 11 + i, 21) + shift * MIN for i, shift in enumerate((-4, -1, 2, 7))]
    for number, moment in enumerate(moments):
        other = export(loaded, seed=100 + number, start=112_000).split(b"\r\n")
        later = moment + rng.choice((0, 1, 6, 20)) * MIN  # The next minutes may be missing too.
        future = part(other, later, loaded.end_us).split(b"\r\n", 1)[1]
        kept = part(whole, loaded.start_us, moment)
        changed = seen(str(number), kept + future, moment)
        events = [[e for e in rows if e[5] <= moment] for rows in full[:2]]
        assert events == list(changed[:2])
        assert [row for row in full[2] if row.available_at_us <= moment] == changed[2]
    assert all(full)


def _edges(period):
    return period.start_us, period.end_us


def test_a_period_without_a_usable_week_is_refused(market):
    # The only week that closes in this period lost a day in the hole.
    req = request(market, WEEK, 3600, us(2024, 9, 13), us(2024, 9, 17), setup=FVG)
    with pytest.raises(fx_study.CoverageError) as caught:
        compute(market, req, None)
    assert str(caught.value) == "fx_study_insufficient_coverage"
    assert "жодної придатної тижневої свічки" in caught.value.message
    # No week closes here at all.
    req = request(market, WEEK, 3600, us(2024, 10, 8), us(2024, 10, 10), setup=FVG)
    with pytest.raises(fx_study.CoverageError):
        compute(market, req, None)


def test_a_year_without_a_usable_month_is_named(market, monkeypatch):
    # March lost four hours, and only March closes in this year.
    years = {
        2023: TimeRange(us(2025, 1, 5), us(2025, 2, 7, 22)),
        2024: TimeRange(us(2025, 3, 23), us(2025, 4, 11, 21)),
    }
    monkeypatch.setattr(hypothesis_run, "year_range", years.__getitem__)
    edges = years[2023].start_us, years[2024].end_us
    req = request(market, MONTH, 3600, *edges, years=[2023, 2024], setup=FVG)
    with pytest.raises(fx_study.CoverageError) as caught:
        compute_years(market, req, None)
    assert "У роках 2024 немає жодної придатної місячної свічки" in caught.value.message


def test_large_candles_are_reported_and_only_entries_need_their_share(market, tmp_path):
    """A few usable weeks are enough, and the result says how many there were."""
    edges = us(2024, 9, 8), us(2024, 10, 18, 21)
    detail, _ = told(market, tmp_path / "run", request(market, WEEK, 3600, *edges, setup=SWEEP))
    entry, weeks = detail["source"]["grids"]
    assert entry["usable_bars"] * 100 >= 90 * entry["session_bars"]
    assert (weeks["timeframe_s"], weeks["bar_rule"]) == (WEEK, "fx-calendar-bars-v1")
    names = ("usable_bars", "gap_bars", "not_loaded_bars", "silent_bars")
    assert weeks["session_bars"] == sum(weeks[name] for name in names) == 6
    assert weeks["not_loaded_bars"] == 1


def test_every_setup_of_a_day_has_five_minutes_for_a_step(market):
    for zone, entry in ALL_PAIRS:
        req = request(market, zone, entry, START, END, setup=FVG)
        assert step_seconds(req) == (300 if entry == 60 or zone >= DAY else 60)


def test_ticks_have_the_same_days(tmp_path):
    from tests.integration.test_fx_ticks import PROFILE, row, source

    loaded, bids, rows = TimeRange(us(2025, 1, 5, 22), us(2025, 1, 24, 22)), {}, []
    for session in fx_m1.sessions(EURUSD, loaded):
        for at in range(session.start_us, session.end_us, MIN):
            bids[at] = bid = 20_000 + len(bids) // 60 * 3 + len(bids) * 7 % 331
            day, clock = wall(at).decode().split("\t")
            rows.append(row(f"{clock}:00.000", f"1.{bid:05}", f"1.{bid + 2:05}", day=day))
    root = tmp_path / "fx-m1"
    fx_ticks.ingest(root, source(tmp_path / "ticks.csv", *rows), PROFILE)
    entry = next(iter(fx_ticks.active_study_series(root)))
    values = {
        **{key: entry[key] for key in PINNED},
        "start_us": str(us(2025, 1, 12)),
        # The last tick is not the end of its minute, so the last day of a file is not whole.
        "end_us": str(us(2025, 1, 23, 22)),
        "direction": "long",
        "zone_tf_s": DAY,
        "observation_tf_s": 3600,
        "setup": FVG,
    }
    req = HypothesisRequest.model_validate(values)
    detail, _ = told(root, tmp_path / "run", req)
    days = [day for day in candles(root, req, loaded.start_us)[DAY][1] if day.kind != "closed"]
    assert len(days) == 14
    assert detail["source"]["grids"][1]["usable_bars"] == 9
    for day in days:
        mine = [bid for at, bid in bids.items() if day.start_us <= at < day.end_us]
        numbers = mine[0], max(mine), min(mine), mine[-1]
        assert day.prices == CandlePrices(*(Decimal(100_000 + v) / 100_000 for v in numbers))
