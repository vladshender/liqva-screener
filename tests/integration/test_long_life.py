"""Setups that wait through closures, silence and gaps, against a literal recount of minutes."""

from collections import Counter
from dataclasses import replace
from decimal import Decimal
import gzip
import json
from random import Random

import pytest

from liqva import hypothesis_run, fx_m1, fx_study
from liqva.domain.hypothesis_comparison import LongLifeMarket, units
from liqva.domain.v2 import TimeRange
from liqva.fx_hours import TradingHours
from liqva.hypothesis_run import compute
from liqva.hypothesis_years import compute_years
from tests.integration.long_market import (
    END,
    FVG,
    HOLE,
    START,
    SWEEP,
    evaluated,
    export,
    normalized,
    reference,
    reference_rows,
    request,
    store,
    tuned,
    two_files,
    wall,
)
from tests.unit.test_fx_m1 import EURUSD, MIN, us, write


@pytest.fixture(scope="module")
def market(tmp_path_factory):
    return store(tmp_path_factory.mktemp("long"), *two_files())


# Setup, entry, and what the recount looks at. One-minute setups need less of the calendar.
RECOUNTED = [
    (60, 60, us(2024, 12, 23, 22), us(2024, 12, 27, 12)),
    (3600, 60, us(2024, 12, 15, 22), us(2025, 1, 3, 22)),
    (3600, 300, START, END),
    (14400, 900, START, END),
    (28800, 3600, START, END),
]


def ordered(events):
    return sorted(events, key=lambda e: (e[0], e[5], e[1] or ""))


@pytest.mark.parametrize("setup", [FVG, SWEEP])
@pytest.mark.parametrize("number", range(len(RECOUNTED)))
def test_a_literal_recount_agrees_at_every_moment(market, number, setup):
    zone, entry, first, end = RECOUNTED[number]
    direction = "long" if (number + (setup == SWEEP)) % 2 else "short"
    req = request(market, zone, entry, first, end, setup=setup, direction=direction)
    spec = tuned(req.spec())
    at, _ = evaluated(market, req, first, spec)
    rows, zones = reference_rows(market, req, first)
    kinds = {row.kind for row in rows}
    assert {"quoted", "gap", "closed"} <= kinds
    assert first > HOLE.end_us or "not_loaded" in kinds
    assert entry > 300 or "silent" in kinds
    full = at(end)
    releases = sorted({row.release for part in (rows, zones) for row in part})
    for moment in [releases[len(releases) * part // 4 - 1] for part in (1, 2, 3)] + [end]:
        partial = at(moment)
        events, pending, met = normalized(partial, direction)
        expected = reference(rows, zones, spec, moment)
        assert ordered(events) == ordered(expected.events)
        assert pending == expected.pending
        assert met == {name: minutes for name, minutes in expected.met.items() if minutes}
        assert partial.events == tuple(e for e in full.events if e.decision_us <= moment)
    assert {"tracking"} <= {e.state for e in full.events}


@pytest.mark.parametrize("setup", [FVG, SWEEP])
@pytest.mark.parametrize("seed", [4, 7, 11])
def test_a_short_wait_runs_out_on_time_in_a_broken_market(tmp_path, monkeypatch, seed, setup):
    """A silence can become known after the deadline of a wait that began just before it."""
    monkeypatch.setattr(fx_study, "MIN_COVERAGE", 0)
    rng, gone = Random(seed), set()
    span = TimeRange(us(2025, 3, 6, 22), us(2025, 3, 11, 6))  # Over a weekend.
    for _ in range(150):
        at = rng.randrange(span.start_us, span.end_us, MIN)
        gone |= set(range(at, at + rng.randint(6, 70) * MIN, MIN))
    root = store(tmp_path, export(span, seed=seed, skip=gone))
    direction = "long" if (seed + (setup == SWEEP)) % 2 else "short"
    edges = span.start_us, span.end_us
    req = request(root, 60, 60, *edges, setup=setup, direction=direction)
    waits = ("return_bars", "rejection_bars") if setup == FVG else ("sweep_bars", "reclaim_bars")
    short = {name: rng.randint(1, 5) for name in (*waits, "target_bars")}
    spec = replace(tuned(req.spec()), **short)
    at, _ = evaluated(root, req, span.start_us, spec)
    rows, zones = reference_rows(root, req, span.start_us)
    releases = sorted({row.release for row in rows})
    for moment in (releases[len(releases) // 2], span.end_us):
        events, pending, met = normalized(at(moment), direction)
        expected = reference(rows, zones, spec, moment)
        assert ordered(events) == ordered(expected.events)
        assert pending == expected.pending
        assert met == {name: minutes for name, minutes in expected.met.items() if minutes}


def test_random_entries_end_by_the_rules_of_the_setup(market):
    """Every candle that could be an entry, against the recount of an open trade."""
    req = request(market, 3600, 300, START, END, setup=SWEEP)
    spec = tuned(req.spec())
    at, candles = evaluated(market, req, START, spec)
    rows, zones = reference_rows(market, req, START)
    whole = TimeRange(START, END)
    random = LongLifeMarket(at(END), candles, TradingHours(EURUSD, START), whole)
    expected = reference(rows, zones, spec, END)
    point, seen = units(Decimal(1)) // 100_000, Counter()
    batches = {}
    for row in expected.rows:
        batches.setdefault(row.release, []).append(row)
    pool = {start: place for hour in random.pools(whole).values() for start, place in hour.items()}
    for number, (start, place) in enumerate(sorted(pool.items())):
        if number % 3:
            continue
        row = expected.rows[expected.starts.index(start)]
        batch = batches[row.release]
        assert row.kind == "quoted"
        assert {r.kind for r in batch if r.start > start} <= {"silent", "gap"}
        reward, risk = ((12, 40), (90, 60), (900, 900))[number % 5 % 3]
        ended = expected.trade(row.release, batch[-1].end, row.close + reward, row.close - risk)
        state = "censored" if ended is None else ended[1]
        assert random.outcome(place, reward * point, risk * point) == state
        seen[state] += 1
    assert min(seen[s] for s in ("reached", "invalidated", "ambiguous", "unknown")) > 0
    assert min(seen[s] for s in ("market_closed", "expired")) > 0


def lines(directory, name="events.jsonl"):
    data = (directory / name).read_bytes()
    data = gzip.decompress(data) if name.endswith(".gz") else data
    return [json.loads(line) for line in data.splitlines()]


def run(root, directory, req):
    directory.mkdir()
    detail = compute(root, req, directory)
    return detail, lines(directory)


def paths(events, *, ignored=("gap_minutes",)):
    """Whole cases by the time of their formation; their keys depend on the revision."""
    names = {e["candidate"]: int(e["event_time_us"]) for e in events if e["previous"] is None}
    cases = {}
    for event in events:
        row = {k: v for k, v in event.items() if k not in ("candidate", *ignored)}
        if row.get("merged_into"):
            row["merged_into"] = names[row["merged_into"]]
        cases.setdefault(names[event["candidate"]], []).append(row)
    return cases


@pytest.mark.parametrize("zone", [300, 3600])
@pytest.mark.parametrize("setup", [FVG, SWEEP])
def test_nothing_changes_where_nothing_was_met_on_the_way(tmp_path, setup, zone):
    """Three days without a missing minute: both versions tell the same story."""
    loaded = TimeRange(us(2025, 3, 9, 22), us(2025, 3, 14, 20))
    root = store(tmp_path, export(loaded))
    # Every wait that begins in this period ends before the weekend.
    start, end = us(2025, 3, 12), us(2025, 3, 13, 12)
    old, new = (
        run(root, tmp_path / name, request(root, zone, 300, start, end, setup=name))
        for name in (setup.replace("-v2", "-v1"), setup)
    )
    before, after = paths(old[1]), paths(new[1])
    # The old version gives the last moment of a period to the next one.
    before, after = (
        {
            key: [e for e in case if int(e["decision_us"]) != end]
            for key, case in cases.items()
            if start < int(case[0]["decision_us"]) < end
        }
        for cases in (before, after)
    )
    assert before == after and len(after) > 3
    assert "history" not in old[0] and new[0]["history"]["known_from_us"] is None


# Neighbouring years around a real New Year, and one that ends before other trading days.
YEARS = {
    2023: TimeRange(us(2024, 12, 9), us(2024, 12, 20, 22)),
    2024: TimeRange(us(2024, 12, 16), us(2024, 12, 31, 22)),
    2025: TimeRange(us(2025, 1, 1), END),
}

SWINGS = {"swing_left": 1, "swing_right": 1}
PATIENT = {
    FVG: {**SWINGS, "return_bars": 100, "rejection_bars": 60, "wick_denominator": 10},
    SWEEP: {**SWINGS, "sweep_bars": 100},
}


@pytest.mark.parametrize("setup", [FVG, SWEEP])
def test_a_case_that_crosses_the_new_year_is_counted_once(market, tmp_path, monkeypatch, setup):
    monkeypatch.setattr(hypothesis_run, "year_range", YEARS.__getitem__)
    first, last = YEARS[2024].start_us, YEARS[2025].end_us
    rules = {"setup": setup, "direction": "short", "parameters": PATIENT[setup]}
    whole = request(market, 3600, 300, first, last, years=[2024, 2025], **rules)
    (tmp_path / "years").mkdir()
    total = compute_years(market, whole, tmp_path / "years")
    parts = {}
    for year in whole.years:
        alone, events = run(market, tmp_path / str(year), whole.of_year(year))
        assert lines(tmp_path / "years", f"events-{year}.jsonl.gz") == events
        parts[year] = alone, events
        [row] = [r for r in total["years"] if r["year"] == year]
        for key in ("summary", "censored", "history", "comparison", "events_sha256"):
            assert row[key] == alone[key]
    (old, ended), (new, begun) = parts.values()
    waiting = {c["candidate"] for c in old["censored"] if c["phase"] != "tracking"}
    formed = {e["candidate"]: e["decision_us"] for e in begun if e["previous"] is None}
    crossed = {k for k, at in formed.items() if int(at) <= YEARS[2025].start_us}
    assert waiting == crossed and len(crossed) == total["handed_over"] > 0
    assert new["summary"]["carried_in"] == len(crossed)
    candidates = old["summary"]["candidates"] + new["summary"]["candidates"] - len(crossed)
    assert total["summary"]["candidates"] == candidates
    assert total["summary"]["carried_in"] == old["summary"]["carried_in"]
    for state, count in total["summary"]["terminal"].items():
        parted = sum(p["summary"]["terminal"][state] for p, _ in parts.values())
        assert count == parted - (len(crossed) if state == "censored" else 0)
    # One uninterrupted period tells the same stories, except for trades open over the holiday.
    _, events = run(market, tmp_path / "whole", request(market, 3600, 300, first, last, **rules))
    open_trades = {c["candidate"] for c in old["censored"]} - waiting
    last_told = {**_by_candidate(ended), **_by_candidate(begun)}
    single = _by_candidate(events)
    assert last_told.keys() == single.keys()
    assert {k: v for k, v in last_told.items() if k not in open_trades} == {
        k: v for k, v in single.items() if k not in open_trades
    }
    # December formations entered in January.
    assert any("tracking" in [e["state"] for e in begun if e["candidate"] == k] for k in crossed)


def _by_candidate(events):
    cases = {}
    for event in events:
        cases.setdefault(event["candidate"], []).append(event)
    return cases


def test_years_with_trading_between_them_do_not_meet(market, tmp_path, monkeypatch):
    monkeypatch.setattr(hypothesis_run, "year_range", YEARS.__getitem__)
    edges = YEARS[2023].start_us, YEARS[2025].end_us
    apart = request(market, 3600, 300, *edges, years=[2023, 2025], setup=SWEEP)
    total = compute_years(market, apart, tmp_path)
    old, new = total["years"]
    assert old["censored"] and total["handed_over"] == 0
    for key in ("candidates", "carried_in"):
        parts = old["summary"][key] + new["summary"][key]
        assert total["summary"][key] == parts
    assert sum(total["summary"]["censored_phase"].values()) == sum(
        sum(row["summary"]["censored_phase"].values()) for row in (old, new)
    )


def test_neighbouring_years_must_name_the_same_cases(market, tmp_path, monkeypatch):
    monkeypatch.setattr(hypothesis_run, "year_range", YEARS.__getitem__)
    real = hypothesis_run.hypothesis_life.owned

    def one_lost(result, start_us):
        mine = real(result, start_us)
        return replace(mine, carried=frozenset(sorted(mine.carried)[1:]))

    monkeypatch.setattr(hypothesis_run.hypothesis_life, "owned", one_lost)
    edges = YEARS[2024].start_us, YEARS[2025].end_us
    joined = request(market, 3600, 300, *edges, years=[2024, 2025], setup=SWEEP)
    with pytest.raises(ValueError, match="hypothesis_years_mismatch"):
        compute_years(market, joined, tmp_path)


@pytest.mark.parametrize("setup", [FVG, SWEEP])
def test_what_an_import_of_older_data_changes(tmp_path, setup):
    first, second = two_files(HOLE.end_us)
    root = store(tmp_path, second)  # From the middle of December.
    changes = {"setup": setup, "direction": "short", "parameters": PATIENT[setup]}
    found = []
    for number, older in enumerate((None, first, export(TimeRange(us(2024, 11, 3, 22), START)))):
        if older:
            fx_m1.ingest(root, write(tmp_path, f"older-{number}.csv", older), EURUSD)
        # This period needs a little of the first file, and nothing of the oldest one.
        req = request(root, 3600, 300, us(2024, 12, 18, 13), END, **changes)
        found.append(run(root, tmp_path / f"run-{number}", req))
    (short, less), (full, more), (same, again) = found
    known = int(short["history"]["known_from_us"])
    assert known == HOLE.end_us
    assert int(full["history"]["start_us"]) < known
    assert full["history"]["known_from_us"] is None
    assert paths(more, ignored=()) == paths(again, ignored=())
    for key in ("summary", "comparison", "history"):
        assert full[key] == same[key]
    before, after = paths(less), paths(more)
    assert before.keys() <= after.keys()
    new = {key for key in after if key not in before}
    assert new and max(new) < known
    # A case that was there is told the same way, unless something older took part in it.
    for key, case in before.items():
        if after[key] != case:
            older = [e for e in after[key] if (e.get("target") or {}).get("pivot_us")]
            targets = [int(e["target"]["pivot_us"]) < known for e in older]
            assert any(targets) or any(e.get("merged_into") in new for e in after[key])


def test_no_later_minute_changes_an_earlier_event(tmp_path):
    """The future is replaced at every step of a gap: before, inside and after five minutes."""
    loaded = TimeRange(us(2025, 3, 11, 22), us(2025, 3, 13, 22))
    gaps = {length: us(2025, 3, 13, 9 + length, 3) for length in (4, 5, 6)}
    skip = {at + i * MIN for length, at in gaps.items() for i in range(length)}
    begins, ends = us(2025, 3, 12, 6), us(2025, 3, 13, 20)
    header, *body = export(loaded, seed=5, skip=skip).split(b"\r\n")
    data = [line for line in body if line]
    times = [
        minute
        for s in fx_m1.sessions(EURUSD, loaded)
        for minute in range(s.start_us, s.end_us, MIN)
        if minute not in skip
    ]
    assert len(times) == len(data)

    def told(name, content, until):
        place = tmp_path / name
        place.mkdir()
        root = store(place, content)
        events = []
        for setup in (FVG, SWEEP):
            req = request(root, 300, 60, begins, ends, setup=setup)
            events.append(evaluated(root, req, loaded.start_us, tuned(req.spec()))[0](ends))
        return [[e for e in normalized(result, "long")[0] if e[5] <= until] for result in events]

    moments = [at + shift * MIN for at in gaps.values() for shift in (3, 5, 6, 7)]
    full = told("full", b"\r\n".join([header, *data]) + b"\r\n", ends)
    rng = Random(3)
    for number, moment in enumerate(moments):
        kept = [line for line, at in zip(data, times) if at < moment]
        silent = moment + rng.choice((1, 2, 6)) * MIN  # The next minutes may be missing too.
        other = export(loaded, seed=number, start=111_000).split(b"\r\n")[1:]
        future = [line for line in other if line and line[:16] >= wall(silent)]
        changed = told(str(number), b"\r\n".join([header, *kept, *future]) + b"\r\n", moment)
        for ours, theirs in zip(full, changed):
            assert [e for e in ours if e[5] <= moment] == theirs
    assert any(e[5] in moments for events in full for e in events)
