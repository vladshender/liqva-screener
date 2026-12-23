"""New timeframes from stored minutes: whole candles, plain recounts, parts, years and the job."""

from bisect import bisect_left
from dataclasses import replace
from datetime import datetime, timedelta, timezone
from decimal import Decimal
import json
from random import Random

import pytest

from liqva import fx_m1, fx_study, fx_ticks
from liqva.domain.features import BarRecord
from liqva.domain.hypothesis import evaluate
from liqva.domain.setups import SETUPS
from liqva.domain.setups.base import PAIRS
from liqva.domain.v2 import TimeRange
from liqva.hypothesis_run import DAY, HypothesisRequest, compute, pinned, prepare
from liqva.services import hypothesis_jobs
from liqva.services.hypothesis_jobs import HypothesisJobs, step_seconds
from liqva.storage import Store
from tests.integration import short_years
from tests.integration.short_years import WORKER, pin, walk
from tests.integration.test_hypothesis_jobs import finished
from tests.unit import hypothesis_reference, sweep_reference
from tests.unit.hypothesis_reference import candle
from tests.unit.test_fx_m1 import EURUSD, MIN, us, write
from tests.unit.test_hypothesis_oracle import normalized as fvg_events
from tests.unit.test_swing_sweep import normalized as sweep_events, ordered

FVG, SWEEP, *_ = SETUPS
# Four weeks around 9 March, when New York changes its clocks and Europe does not yet.
START, END = us(2025, 2, 24), us(2025, 3, 21, 21)
CUT = us(2025, 3, 13, 9, 17)
HOURS = 60 * MIN


def holes():
    """Outages, single quiet minutes and missing minutes at the end of an hour."""
    rng, gone = Random(41), set()
    for at in (us(2025, 3, 6, 11, 8), us(2025, 3, 11, 8, 20), us(2025, 3, 14, 15, 10)):
        gone |= set(range(at, at + 40 * MIN, MIN))
    gone |= {rng.randrange(START, END, MIN) for _ in range(120)}
    for _ in range(25):
        gone.add(rng.randrange(START, END, HOURS) - MIN)
    return gone


@pytest.fixture(scope="module")
def stores(tmp_path_factory):
    """Two stores with the same minutes before the cut and different ones after it."""
    tmp, gone = tmp_path_factory.mktemp("timeframes"), holes()
    first = walk(EURUSD, TimeRange(START, END), "tf", skip=lambda m: m in gone).splitlines()
    cut = datetime.fromtimestamp(CUT // 10**6, timezone.utc) + timedelta(hours=2)  # Server time.
    place = bisect_left(first, f"{cut:%Y.%m.%d\t%H:%M}".encode(), lo=1)
    rng, other = Random("other"), first[:place]
    for line in first[place:]:
        date, time, opening, high, low, close, *rest = line.split(b"\t")
        if rng.random() < 0.004:
            continue
        shift = Decimal(rng.randint(1, 60)) / 100_000
        prices = (opening, Decimal(high.decode()) + shift, Decimal(low.decode()) - shift, close)
        other.append(
            b"\t".join(
                [
                    date,
                    time,
                    *(p if isinstance(p, bytes) else str(p).encode() for p in prices),
                    *rest,
                ]
            )
        )
    roots = []
    for name, lines in (("first", first), ("other", other)):
        root = tmp / name / "fx-m1"
        fx_m1.ingest(root, write(tmp, name + ".csv", b"\r\n".join(lines) + b"\r\n"), EURUSD)
        roots.append(root)
    return roots


def request(root, zone, entry, start=us(2025, 3, 5), end=END, **changes):
    return HypothesisRequest.model_validate(
        {
            **pin(root, EURUSD),
            "start_us": str(start),
            "end_us": str(end),
            "direction": "long",
            "zone_tf_s": zone,
            "observation_tf_s": entry,
            **changes,
        }
    )


def rows_of(root, req):
    found = []
    with pinned(root, req) as (ref, read):
        for tf in (req.zone_tf_s, req.observation_tf_s):
            series, bars, _ = prepare(read, ref, req, tf, 28 * DAY)
            found.append((series, [BarRecord(series, bar) for bar in bars]))
    return found


# Setup, entry and a period short enough for a slow recount.
RECOUNTED = [
    (60, 60, us(2025, 3, 14, 10), us(2025, 3, 14, 23)),
    (900, 300, us(2025, 3, 7), us(2025, 3, 11)),
    (3600, 60, us(2025, 3, 10), us(2025, 3, 12)),
    (14400, 900, us(2025, 3, 5), us(2025, 3, 15)),
    (28800, 3600, us(2025, 3, 3), END),
]


@pytest.mark.parametrize("setup", [FVG, SWEEP])
@pytest.mark.parametrize("number", range(len(RECOUNTED)))
def test_a_plain_recount_agrees_at_every_moment(stores, number, setup):
    zone, entry, start, end = RECOUNTED[number]
    # Every setup and every pair of neighbours has both sides.
    direction = "short" if (number + (setup == SWEEP)) % 2 else "long"
    root = stores[0]
    req = request(root, zone, entry, start, end, setup=setup, direction=direction)
    spec = replace(req.spec(), swing_left=1, swing_right=1)
    if setup == FVG:
        spec = replace(spec, wick_denominator=5)
    (zones, zrows), (obs, rows) = rows_of(root, req)
    if zone == 60:  # Most of the warm-up is only more of the same for the slow recount.
        rows = zrows = rows[-2200:]
    seen = [candle(r, direction) for r in zrows], [candle(r, direction) for r in rows]
    assert {"declared_closed", "gap"} <= {bar.issue for bar in seen[1]}
    assert any(bar.release > bar.end for bar in seen[0])
    assert any(bar.release > bar.end for bar in seen[1])
    stream = {} if zone == entry else {"zone_series": zones, "zone_bars": zrows}
    recount, events_of = (
        (hypothesis_reference.reference, fvg_events)
        if setup == FVG
        else (sweep_reference.reference, sweep_events)
    )
    full = evaluate(spec, obs, rows, as_of_us=end - 1, **stream)
    assert len(full.events) > 4
    releases = sorted({bar.release for part in seen for bar in part if bar.release < end})
    for at in [releases[len(releases) * part // 4 - 1] for part in (1, 2, 3)] + [end - 1]:
        partial = evaluate(spec, obs, rows, as_of_us=at, **stream)
        actual, open_phases = events_of(partial, direction)
        expected, pending = recount(*([b for b in p if b.release <= at] for p in seen), spec)
        assert ordered(actual) == ordered(expected)
        assert open_phases == pending
        assert partial.events == tuple(e for e in full.events if e.decision_us <= at)


@pytest.mark.parametrize(
    "day,first", [((2025, 3, 3), 22), ((2025, 3, 10), 21), ((2025, 3, 17), 21)]
)
def test_eight_hours_are_built_from_their_minutes(stores, day, first):
    """The edges are written by hand: in the second and third week only New York has summer time."""
    root = stores[0]
    monday = us(*day)
    edges = [monday + h * HOURS for h in (first - 24, first - 16, first - 8, first)]
    with fx_m1.reader(root) as reader:
        revision = reader.revision(EURUSD.series_id, pin(root, EURUSD)["revision_id"])
        for shift in range(5):
            start, end = edges[0] + shift * DAY, edges[-1] + shift * DAY
            found = reader.completed(revision, TimeRange(start, end), 28800, study=True)
            assert [bar.bar.start_us for bar in found] == [e + shift * DAY for e in edges[:-1]]
            for item in found:
                span = TimeRange(item.bar.start_us, item.bar.end_us)
                minutes = list(reader.minutes(revision, span))
                assert span.end_us - span.start_us == 8 * HOURS
                # The server's week opens at 22:00 UTC, an hour after New York's in summer time.
                late = HOURS if first == 21 and shift == 0 and span.start_us == start else 0
                assert item.session_minutes == (8 * HOURS - late) // MIN
                assert item.present_minutes == len(minutes)
                if item.bar.coverage != "complete":
                    ends = {span.start_us, span.end_us - MIN}
                    lost_edge = not ends <= {m.time_us for m in minutes}
                    assert item.bar.open is None and (item.missing_minutes > 2 or lost_edge)
                    continue
                prices = (
                    minutes[0].open,
                    max(m.high for m in minutes),
                    min(m.low for m in minutes),
                    minutes[-1].close,
                )
                bar = item.bar
                assert (bar.open, bar.high, bar.low, bar.close) == tuple(
                    Decimal(p) / 100_000 for p in prices
                )


@pytest.mark.parametrize("zone,entry", [(60, 60), (900, 60), (14400, 900), (28800, 3600)])
def test_later_minutes_never_change_an_earlier_event(stores, tmp_path, zone, entry):
    found = []
    start = us(2025, 3, 11) if entry == 60 else us(2025, 3, 5)
    for number, root in enumerate(stores):
        out = tmp_path / str(number)
        out.mkdir()
        parameters = {"swing_left": 1, "swing_right": 1}
        end = us(2025, 3, 15) if entry == 60 else END
        compute(
            root, request(root, zone, entry, start, end, setup=SWEEP, parameters=parameters), out
        )
        events = [json.loads(line) for line in (out / "events.jsonl").read_bytes().splitlines()]
        # The names of candidates come from the revision, so they are replaced by their order.
        names = {}
        for event in events:
            for key in ("candidate", "merged_into"):
                if key in event:
                    event[key] = names.setdefault(event[key], len(names))
        found.append(events)
    before = [[e for e in events if int(e["decision_us"]) < CUT] for events in found]
    assert before[0] == before[1] and before[0]
    assert found[0] != found[1]


@pytest.mark.parametrize("zone,entry", [(60, 60), (900, 300), (14400, 900), (28800, 3600)])
def test_the_size_of_a_part_changes_nothing(stores, tmp_path, zone, entry):
    root = stores[0]
    # An edge of neither grid: whole candles inside the period are used.
    start, end = us(2025, 3, 10, 3), us(2025, 3, 12, 10) if zone == 60 else us(2025, 3, 20, 10)
    details = []
    for name, chunk in (("a", 28 * DAY), ("b", 5 * HOURS), ("c", 3 * DAY + 7 * HOURS)):
        (tmp_path / name).mkdir()
        req = request(root, zone, entry, start, end, setup=SWEEP)
        details.append(compute(root, req, tmp_path / name, chunk_us=chunk))
        for file in ("result.json", "events.jsonl"):
            assert (tmp_path / name / file).read_bytes() == (tmp_path / "a" / file).read_bytes()
    grids = {grid["timeframe_s"]: grid for grid in details[0]["source"]["grids"]}
    assert set(grids) == {zone, entry}
    warmup = 7 * DAY if zone >= 14400 else 2 * DAY
    for tf, grid in grids.items():
        opened = int(grid["warmup_start_us"])
        assert 0 <= opened - (start - warmup) < tf * 10**6
        assert fx_m1.close_at_or_after(opened, tf) == opened


def test_a_year_of_minutes_is_read_in_parts_the_reader_allows(stores):
    root = stores[0]
    req = request(root, 60, 60, us(2025, 2, 26), END)
    asked = []
    with pinned(root, req) as (ref, read):

        def tracked(bounds, tf):
            asked.append((bounds.end_us - bounds.start_us) // (tf * 10**6))
            return read(bounds, tf)

        prepare(tracked, ref, req, 60, 28 * DAY)
    assert len(asked) == 2 and max(asked) <= fx_m1.MAX_OUTPUT_BARS < sum(asked)


def test_both_timeframes_need_enough_whole_candles(tmp_path):
    """One lost minute in six spoils most quarters of an hour and few minutes."""
    root, start = tmp_path / "fx-m1", us(2025, 3, 10)
    data = walk(
        EURUSD, TimeRange(start, us(2025, 3, 14)), 1, skip=lambda m: m // MIN % 45 in (3, 4, 20)
    )
    lines = data.replace(b"\t9\t0\t0", b"\t99\t0\t0")  # Busy minutes: a missing one is a gap.
    fx_m1.ingest(root, write(tmp_path, "holes.csv", lines), EURUSD)
    bounds = us(2025, 3, 12, 1), us(2025, 3, 13, 21)
    assert compute(root, request(root, 60, 60, *bounds), None)["grids"][0]["usable_bars"]
    with pytest.raises(fx_study.CoverageError):
        compute(root, request(root, 900, 60, *bounds), None)
    with pytest.raises(fx_study.CoverageError):  # Not one whole candle of eight hours.
        compute(root, request(root, 28800, 3600, us(2025, 3, 12, 6), us(2025, 3, 12, 7)), None)


def test_ticks_have_the_same_eight_hours(tmp_path):
    from tests.integration.test_fx_ticks import PROFILE, row, source

    root, opened = tmp_path / "fx-m1", datetime(2025, 1, 6)
    rows = []
    for n in range(4 * 1440 + 1):
        at, bid = opened + timedelta(minutes=n), 20_000 + n * 7 % 331
        rows.append(
            row(f"{at:%H:%M}:00.000", f"1.{bid:05}", f"1.{bid + 2:05}", day=f"{at:%Y.%m.%d}")
        )
    fx_ticks.ingest(root, source(tmp_path / "ticks.csv", *rows), PROFILE)
    entry = next(iter(fx_ticks.active_study_series(root)))
    ticks = {key: entry[key] for key in short_years.PINNED}
    values = {
        **ticks,
        "start_us": str(us(2025, 1, 6)),
        "end_us": str(us(2025, 1, 9, 22)),
        "direction": "long",
        "zone_tf_s": 28800,
        "observation_tf_s": 3600,
    }
    (tmp_path / "out").mkdir()
    detail = compute(root, HypothesisRequest.model_validate(values), tmp_path / "out")
    assert [(g["timeframe_s"], g["session_bars"]) for g in detail["source"]["grids"]] == [
        (3600, 94),
        (28800, 11),
    ]
    with fx_ticks.reader(root, fx_ticks.REVISION_PREFIX + entry["manifest_sha256"]) as reader:
        start = us(2025, 1, 6, 6)
        [bar] = reader.completed(TimeRange(start, start + 8 * HOURS), 28800, study=True)
    bids = [20_000 + n * 7 % 331 for n in range(480, 960)]
    assert (bar.bar.open, bar.bar.high, bar.bar.low, bar.bar.close) == tuple(
        Decimal(100_000 + v) / 100_000 for v in (bids[0], max(bids), min(bids), bids[-1])
    )


def test_only_one_minute_entries_have_five_minutes_for_a_step(stores, tmp_path, monkeypatch):
    seconds = {pair: step_seconds(request(stores[0], *pair)) for pair in PAIRS}
    assert {pair for pair, limit in seconds.items() if limit == 300} == {
        pair for pair in seconds if pair[1] == 60
    }
    assert {limit for pair, limit in seconds.items() if pair[1] != 60} == {60}
    clock, stage = [0.0], tmp_path

    class Child:
        def wait(self, timeout):
            clock[0] += 10
            raise hypothesis_jobs.subprocess.TimeoutExpired("worker", timeout)

    store = Store(tmp_path / "owner")
    jobs = HypothesisJobs(store)
    try:
        monkeypatch.setattr(hypothesis_jobs.time, "monotonic", lambda: clock[0])
        monkeypatch.setattr(hypothesis_jobs, "spawn_worker", lambda *_a, **_k: Child())
        monkeypatch.setattr(hypothesis_jobs, "reap_worker", lambda _child: None)
        for limit in (60, 300):
            clock[0] = 0
            with pytest.raises(ValueError, match="study_timeout"):
                jobs._child(stage, limit)
            assert clock[0] == limit
    finally:
        jobs.close()
        store.close()


@pytest.fixture
def owner(stores, tmp_path):
    store = Store(tmp_path / "owner")
    (store.root / "fx-m1").mkdir()
    name = fx_m1.DATABASE
    (store.root / "fx-m1" / name).write_bytes((stores[0] / name).read_bytes())
    jobs = HypothesisJobs(store)
    try:
        yield store, jobs
    finally:
        jobs.close()
        store.close()


@pytest.mark.parametrize(
    "change,code,words",
    [
        (
            "from dataclasses import replace\n"
            "real = hypothesis_run.HypothesisRequest.spec\n"
            "hypothesis_run.HypothesisRequest.spec = lambda self: replace(real(self), active_limit=2)",
            "hypothesis_active_limit",
            "активних випадків",
        ),
        ("hypothesis_run.EVENTS_LIMIT = 5000", "hypothesis_artifact_limit", "Подій більше"),
    ],
)
def test_too_much_is_refused_in_plain_words_and_nothing_is_kept(
    owner, monkeypatch, change, code, words
):
    store, jobs = owner
    short_years.cut(monkeypatch, WORKER.replace("# HERE", change))
    req = request(store.root / "fx-m1", 900, 300, setup=SWEEP)
    job = finished(jobs, "large", req)
    assert (job["state"], job["error_code"], job["run_id"]) == ("failed", code, None)
    assert words in job["message"]
    assert not list(jobs.base.iterdir())
    assert not store.heavy.locked()


def test_a_run_on_new_timeframes_is_saved_repeated_and_counted(owner):
    store, jobs = owner
    req = request(store.root / "fx-m1", 14400, 900, us(2025, 3, 3), setup=SWEEP)
    first = finished(jobs, "one", req)
    assert first["state"] == "succeeded", first
    assert jobs.start("one", req) == first
    again = finished(jobs, "two", req)
    for file in ("request.json", "result.json", "events.jsonl"):
        runs = [(jobs.base / job["run_id"] / file).read_bytes() for job in (first, again)]
        assert runs[0] == runs[1]
    value = jobs.read(first["run_id"])
    assert (value["request"]["zone_tf_s"], value["request"]["observation_tf_s"]) == (14400, 900)
    assert value["summary"]["candidates"] > 0
    counted = jobs.attempts.summary()["total"]
    assert (counted["variants"], counted["checks"]) == (1, 1)
    # Another entry timeframe is another variant.
    assert finished(
        jobs, "three", request(store.root / "fx-m1", 14400, 3600, us(2025, 3, 3), setup=SWEEP)
    )
    assert jobs.attempts.summary()["total"]["variants"] == 2
