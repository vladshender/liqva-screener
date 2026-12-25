"""Levels from hours of a day against a literal recount of minutes, and what they cannot know."""

from collections import Counter
from random import Random

import pytest

from liqva import fx_m1, fx_study, hypothesis_life
from liqva.domain.v2 import TimeRange
from liqva.fx_hours import TradingHours
from tests.integration.long_market import (
    END,
    HOLE,
    START,
    evaluated,
    export,
    normalized,
    reference_rows,
    request,
    store,
    tuned,
    two_files,
    wall,
)
from tests.integration.test_long_life import ordered, run
from tests.unit import session_reference
from tests.unit.test_fx_m1 import EURUSD, MIN, us

HOUR = 60 * MIN
SESSION = "session-sweep-reclaim-v1"


def hours(city, start, end):
    return {"city": city, "start": start, "end": end}


@pytest.fixture(scope="module")
def market(tmp_path_factory):
    return store(tmp_path_factory.mktemp("sessions"), *two_files())


def minutes(root, req, first):
    """What the store holds, minute by minute."""
    end = int(req.end_us)
    with fx_m1.reader(root) as reader:
        revision = reader.revision(req.series_id, req.revision_id)
        present, status, _ = fx_m1.minute_statuses(
            EURUSD,
            TimeRange(first, end),
            reader.loaded(revision),
            lambda bounds: reader.minutes(revision, bounds),
            stable_release=True,
        )
    return {m: (b.open, b.high, b.low, b.close) for m, b in present.items()}, status


def recounted(root, req, first):
    rows, _ = reference_rows(root, req, first)
    around = TimeRange(first - 30 * 24 * HOUR, int(req.end_us) + 60 * 24 * HOUR)
    sessions = [(s.start_us, s.end_us) for s in fx_m1.sessions(EURUSD, around)]
    found = session_reference.windows(
        req.level_hours.model_dump(),
        *minutes(root, req, first),
        sessions,
        rows,
        req.direction,
        first,
        int(req.end_us),
    )
    return rows, sessions, found


def told(windows):
    return [(w.start_us, w.end_us, w.known_us, w.refused) for w in windows]


def plain(windows):
    return [(w.start, w.end, w.known, w.reason) for w in windows]


CASES = [
    # Hours, entry, direction, reasons for no level that this market meets on the way.
    (hours("london", "00:00", "08:00"), 300, "long", {"gap", "not_loaded"}),
    (hours("london", "00:00", "08:00"), 60, "short", {"gap", "not_loaded"}),
    (hours("tokyo", "09:00", "15:00"), 900, "short", {"gap", "not_loaded"}),
    # Over midnight.
    (hours("new_york", "19:00", "02:00"), 300, "short", {"gap", "not_loaded"}),
    # Over the close of a week, and over its opening.
    (hours("london", "21:00", "23:00"), 3600, "long", {"closed"}),
    (hours("tokyo", "06:00", "08:00"), 900, "short", {"closed"}),
    (hours("london", "13:00", "17:00"), 900, "long", {"gap"}),
    # A single candle of entry.
    (hours("new_york", "17:00", "17:05"), 300, "long", set()),
]


@pytest.mark.parametrize("number", range(len(CASES)))
def test_a_literal_recount_agrees_at_every_moment(market, number):
    clock, entry, direction, reasons = CASES[number]
    # A setup timeframe has no part in the levels, so any will do.
    zone = (3600, 14400, 28800, 60)[number % 4] if entry == 60 else (3600, 14400)[number % 2]
    req = request(
        market, zone, entry, START, END, setup=SESSION, direction=direction, level_hours=clock
    )
    spec = tuned(req.spec())
    at, _ = evaluated(market, req, START, spec)
    rows, sessions, found = recounted(market, req, START)
    assert {w.reason for w in found} == {None, *reasons}
    full = at(END)
    assert told(full.windows) == plain(found)
    releases = sorted({row.release for row in rows})
    seen = Counter()
    for moment in [releases[len(releases) * part // 4 - 1] for part in (1, 2, 3)] + [END]:
        partial = at(moment)
        events, pending, met = normalized(partial, direction)
        expected = session_reference.SessionSweep(rows, sessions, spec, moment, found).paths()
        assert ordered(events) == ordered(expected.events)
        assert pending == expected.pending
        assert met == {name: value for name, value in expected.met.items() if value}
        assert partial.events == tuple(e for e in full.events if e.decision_us <= moment)
        assert told(partial.windows) == plain([w for w in found if w.known <= moment])
        seen.update(e.state for e in partial.events)
    # Every event says of which hours the level is.
    formed = [e for e in full.events if e.previous is None]
    assert [(e.window.start_us, e.window.end_us) for e in formed] == [
        (w.start, w.end) for w in found if w.reason is None
    ]
    assert all(e.window is None for e in full.events if e.previous is not None)
    assert len(formed) > 15 and seen["await_reclaim"]


@pytest.mark.parametrize("seed", [2, 3, 5, 8])
def test_a_broken_market_and_any_hours(tmp_path, monkeypatch, seed):
    """Gaps of every length at any place, short waits, and hours chosen by chance."""
    monkeypatch.setattr(fx_study, "MIN_COVERAGE", 0)
    rng, gone = Random(seed), set()
    # Over the weekend when only New York changes its clock.
    span = TimeRange(us(2025, 3, 2, 22), us(2025, 3, 14, 21))
    for _ in range(110):
        at = rng.randrange(span.start_us, span.end_us, MIN)
        gone |= set(range(at, at + rng.choice((1, 3, 5, 6, 12, 40)) * MIN, MIN))
    root = store(tmp_path, export(span, seed=seed, skip=gone))
    seen = Counter()
    for city in ("london", "new_york", "tokyo"):
        entry = rng.choice((60, 300, 900))
        start = rng.randrange(0, 1440, entry // 60)
        end = (start + rng.randrange(entry // 60, 600, entry // 60)) % 1440
        clock = hours(city, *(f"{m // 60:02}:{m % 60:02}" for m in (start, end)))
        direction = rng.choice(("long", "short"))
        req = request(
            root,
            3600,
            entry,
            span.start_us,
            span.end_us,
            setup=SESSION,
            direction=direction,
            level_hours=clock,
            parameters={"reclaim_bars": rng.randint(1, 6)},
        )
        spec = tuned(req.spec())
        at, _ = evaluated(root, req, span.start_us, spec)
        rows, sessions, found = recounted(root, req, span.start_us)
        result = at(span.end_us)
        assert told(result.windows) == plain(found) and len(found) > 5
        events, pending, met = normalized(result, direction)
        expected = session_reference.SessionSweep(rows, sessions, spec, span.end_us, found).paths()
        assert ordered(events) == ordered(expected.events)
        assert pending == expected.pending
        assert met == {name: value for name, value in expected.met.items() if value}
        seen.update(w.reason for w in found)
    assert seen[None] and seen["gap"] and seen["closed"] and not seen["not_loaded"]


def test_the_entry_and_the_setup_timeframe_do_not_change_the_levels(market):
    """A window that is whole for every entry timeframe has one price; the setup adds nothing."""
    found = {}
    for zone, entry in ((3600, 60), (3600, 300), (3600, 900), (3600, 3600), (28800, 300)):
        req = request(
            market,
            zone,
            entry,
            START,
            END,
            setup=SESSION,
            level_hours=hours("london", "00:00", "08:00"),
        )
        at, _ = evaluated(market, req, START)
        result = at(END)
        prices = {e.window.start_us: e.level.price for e in result.events if e.previous is None}
        found[zone, entry] = {
            w.start_us: (w.refused, prices.get(w.start_us)) for w in result.windows
        }
    # The same windows are refused for the same reasons, whatever the entry candle is.
    assert len({tuple(sorted(x.items(), key=lambda i: i[0])) for x in found.values()}) == 1
    assert sum(price is not None for _, price in found[3600, 60].values()) > 15


# ---- what is known when


def test_no_later_minute_changes_a_level_or_an_entry(tmp_path):
    """Every minute after a moment is replaced by others: what was decided stays."""
    span = TimeRange(us(2025, 3, 10, 21), us(2025, 3, 14, 20))
    root, other = tmp_path / "one", tmp_path / "two"
    clock = hours("london", "00:00", "08:00")
    data = export(span, seed=3)
    header, *rows = [line for line in data.split(b"\r\n") if line]
    strange = [line for line in export(span, seed=99, start=112_000).split(b"\r\n") if line][1:]
    keys = {"setup": SESSION, "level_hours": clock}
    root.mkdir()
    other.mkdir()
    root = store(root, data)
    begins = us(2025, 3, 12)
    req = request(root, 3600, 300, begins, us(2025, 3, 14, 12), **keys)
    at, _ = evaluated(root, req, span.start_us)
    whole = at(int(req.end_us))
    levels = [e for e in whole.events if e.previous is None]
    assert len(levels) == 4 and any(e.state == "tracking" for e in whole.events)
    for number, moment in enumerate(
        [us(2025, 3, 12, 7, 55), us(2025, 3, 12, 8), us(2025, 3, 12, 8, 5), us(2025, 3, 13, 9, 35)]
    ):
        place = (moment - span.start_us) // MIN
        # The first minute of the market is 21:00, and it never closes during these days.
        changed = b"\r\n".join([header, *rows[:place], *strange[place:]]) + b"\r\n"
        (other / str(number)).mkdir()
        twin = store(other / str(number), changed)
        late, _ = evaluated(
            twin, request(twin, 3600, 300, begins, int(req.end_us), **keys), span.start_us
        )
        again = late(int(req.end_us))
        assert again.events != whole.events

        def stories(result):
            names = {e.candidate: e.event_time_us for e in result.events if e.previous is None}
            return [
                (names[e.candidate], e.state, e.reason, e.level, e.stop, e.target, e.decision_us)
                for e in result.events
                if e.decision_us <= moment
            ]

        assert stories(again) == stories(whole) != []
        assert [w for w in again.windows if w.known_us <= moment] == [
            w for w in whole.windows if w.known_us <= moment
        ]


def story(tmp_path, price, *, entry=300, first=None, last=None, skip=(), **changes):
    """Events of a market whose every minute is drawn by hand around 1.10000, in points."""
    first, last = first or us(2025, 1, 14, 22), last or us(2025, 1, 17, 22)
    lines = [fx_m1.HEADER]
    for session in fx_m1.sessions(EURUSD, TimeRange(first, last)):
        for minute in range(session.start_us, session.end_us, MIN):
            if minute in skip:
                continue
            low, high = price(minute)
            cells = (low + (high - low) // 2, high, low, low + (high - low) // 2)
            values = "\t".join(f"1.{10_000 + v:05d}" for v in cells)
            lines.append(f"{wall(minute).decode()}:00\t{values}\t50\t0\t0")
    root = store(tmp_path, ("\r\n".join(lines) + "\r\n").encode())
    keys = {"setup": SESSION, "level_hours": hours("london", "00:00", "08:00"), **changes}
    req = request(root, 3600, entry, first, last, **keys)
    at, rows = evaluated(root, req, first, tuned(req.spec()))
    return at(last), rows


def states(result, place=0):
    [name] = [e.candidate for e in result.events if e.previous is None][place : place + 1]
    return [(e.state, e.reason, e.decision_us) for e in result.events if e.candidate == name]


DAY_ONE = us(2025, 1, 15)  # A Wednesday; London has no summer time in January.


def dips(*marks, usual=(0, 10), low=-100):
    """Flat at 100..110, the low of the hours at `low`, and drawn minutes."""
    drawn = dict(marks)

    def price(minute):
        if minute in drawn:
            return drawn[minute]
        if minute == DAY_ONE + 3 * HOUR:
            return low, 10
        return usual

    return price


def test_exactly_at_the_level_is_not_a_sweep_and_one_point_further_is(tmp_path):
    at = DAY_ONE + 10 * HOUR
    result, _ = story(tmp_path, dips((at, (-100, 0)), (at + HOUR, (-101, 0))))
    formed, swept, back, *_ = states(result)
    assert formed == ("await_sweep", "hours_ended", DAY_ONE + 8 * HOUR)
    [level] = [e for e in result.events if e.previous is None][:1]
    assert int(level.level.price.scaleb(5)) == 109_900
    assert swept == ("await_reclaim", "level_swept", at + HOUR + 5 * MIN)
    assert back == ("confirmed", "closed_back", at + HOUR + 5 * MIN)


def test_a_second_sweep_gives_nothing_new(tmp_path):
    first, second = DAY_ONE + 10 * HOUR, DAY_ONE + 14 * HOUR
    result, _ = story(tmp_path, dips((first, (-105, 0)), (second, (-120, 0))))
    assert [state for state, *_ in states(result)][:3] == [
        *("await_sweep", "await_reclaim", "confirmed")
    ]
    assert (
        sum(
            e.reason == "level_swept" and e.decision_us < DAY_ONE + 24 * HOUR for e in result.events
        )
        == 1
    )


def test_a_candle_opened_inside_the_hours_belongs_to_them(tmp_path):
    """The price under the old low in the last candle of the hours only makes the level lower."""
    last = DAY_ONE + 8 * HOUR - MIN
    result, _ = story(tmp_path, dips((last, (-130, 0)), (DAY_ONE + 8 * HOUR, (-125, 0))))
    formed = next(e for e in result.events if e.previous is None)
    assert int(formed.level.price.scaleb(5)) == 109_870
    # The next candle did not reach the new low, so nothing is taken.
    assert [e.reason for e in result.events if e.candidate == formed.candidate][1:2] != [
        "level_swept"
    ]


def test_a_last_candle_known_late_closes_a_level_taken_before(tmp_path):
    """Silence over the end of the hours: the level is known only after the next candle closed."""
    end = DAY_ONE + 8 * HOUR
    skip = {end - 2 * MIN, end - MIN, end, end + MIN}
    # The minute that ends the silence has closed at 08:03; the first candle after it at 08:05.
    result, _ = story(tmp_path, dips((end + 3 * MIN, (-110, 0))), skip=skip)
    [window] = [w for w in result.windows if w.end_us == end]
    assert (window.refused, window.known_us) == (None, end + 3 * MIN)
    # The candle that opened at 08:00 opened before the level was known: it cannot take it.
    assert states(result)[1] == ("invalidated", "taken_before_known", end + 5 * MIN)


# ---- how long a level lives


def lifetime(tmp_path, first, last, sweep, start, **changes):
    """The level of the window that begins at `start`, taken in one minute and nowhere else."""

    def price(minute):
        if minute == start + HOUR:
            return -100, 10
        return (-101, 0) if minute == sweep else (0, 10)

    result, _ = story(tmp_path, price, first=first, last=last, **changes)
    [name] = [
        e.candidate for e in result.events if e.window is not None and e.window.start_us == start
    ]
    return [e for e in result.events if e.candidate == name]


@pytest.mark.parametrize(
    "first, last, start, ends",
    [
        # An ordinary day.
        (us(2025, 1, 14, 22), us(2025, 1, 17, 22), us(2025, 1, 15), us(2025, 1, 16, 8)),
        # Friday to Monday.
        (us(2025, 1, 14, 22), us(2025, 1, 21, 22), us(2025, 1, 17), us(2025, 1, 20, 8)),
        # Before Christmas: closed on the 25th, opened again in the evening.
        (us(2024, 12, 22, 22), us(2024, 12, 27, 22), us(2024, 12, 24), us(2024, 12, 26, 8)),
    ],
)
def test_the_last_candle_of_the_life_and_the_first_after_it(tmp_path, first, last, start, ends):
    for name, sweep, expected in (
        ("last", ends - MIN, "level_swept"),
        ("after", ends, "not_swept"),
    ):
        (tmp_path / name).mkdir()
        events = lifetime(tmp_path / name, first, last, sweep, start)
        assert events[0].deadline_us == ends + 5 * MIN
        assert events[1].reason == expected
        # Whatever happens in it, the first candle after the life only ends the case.
        assert events[1].decision_us == (ends if expected == "level_swept" else ends + 5 * MIN)


def test_a_gap_in_the_next_window_does_not_make_the_life_longer(tmp_path):
    start, ends = us(2025, 1, 15), us(2025, 1, 16, 8)
    gap = {us(2025, 1, 16, 3) + i * MIN for i in range(40)}
    events = lifetime(
        tmp_path, us(2025, 1, 14, 22), us(2025, 1, 17, 22), ends + HOUR, start, skip=gap
    )
    assert [e.reason for e in events] == ["hours_ended", "not_swept"]
    assert events[0].deadline_us == ends + 5 * MIN


# ---- windows that give no level


@pytest.mark.parametrize(
    "missing, reason",
    [
        (range(180, 185), None),  # Five minutes in a row are silence.
        (range(180, 186), "gap"),
        (range(0, 6), "gap"),
        (range(474, 480), "gap"),
    ],
)
def test_a_gap_of_five_minutes_and_of_six(tmp_path, missing, reason):
    skip = {DAY_ONE + m * MIN for m in missing}
    result, _ = story(tmp_path, dips(), skip=skip)
    [window] = [w for w in result.windows if w.start_us == DAY_ONE]
    assert window.refused == reason


def test_hours_of_silence_alone_have_a_reason_of_their_own(tmp_path):
    """The five minutes after 17:00 in New York, when nothing is quoted on one evening."""
    evening = us(2025, 1, 15, 22)
    skip = {evening + m * MIN for m in range(5)}
    clock = hours("new_york", "17:00", "17:05")
    result, _ = story(tmp_path, dips(), skip=skip, level_hours=clock)
    found = {w.start_us: (w.refused, w.known_us) for w in result.windows}
    # It is over when the first minute after the silence has closed.
    assert found[evening] == ("no_quotes", evening + 6 * MIN)
    assert found[evening - 24 * HOUR][0] is found[evening + 24 * HOUR][0] is None


def test_a_level_never_comes_from_what_was_not_loaded(market):
    """The hole between two files, from the evening of the 17th to the morning of the 18th."""
    clock = hours("london", "00:00", "08:00")
    req = request(market, 3600, 300, START, END, setup=SESSION, level_hours=clock)
    at, _ = evaluated(market, req, START)
    by_day = {w.start_us: w.refused for w in at(END).windows}
    assert by_day[us(2024, 12, 18)] == "not_loaded"
    assert HOLE.start_us < us(2024, 12, 18) < HOLE.end_us
    assert by_day[us(2024, 12, 17)] is None
    # Christmas and the New Year have no trading in these hours: they are not windows at all.
    for closed in (us(2024, 12, 25), us(2025, 1, 1), us(2024, 12, 14)):
        assert closed not in by_day


# ---- the period and its history


@pytest.mark.parametrize("entry", [60, 300, 3600])
def test_a_longer_history_adds_nothing_to_a_period(market, tmp_path, entry):
    """What the run reads before its period is enough for every level that is still alive."""
    clock = hours("new_york", "19:00", "02:00")
    keys = {"setup": SESSION, "level_hours": clock, "parameters": {"reclaim_bars": 90}}
    for number, start in enumerate((us(2024, 12, 26, 22), us(2025, 1, 6, 5), us(2025, 1, 2, 7))):
        req = request(market, 3600, entry, start, us(2025, 1, 10, 22), **keys)
        detail, events = run(market, tmp_path / f"{entry}-{number}", req)
        at, _ = evaluated(market, req, START)
        whole = hypothesis_life.owned(at(int(req.end_us)), start)
        assert [e["decision_us"] for e in events] == [
            str(e.decision_us) for e in whole.result.events
        ]
        assert [e["candidate"] for e in events] == [e.candidate for e in whole.result.events]
        assert detail["summary"]["level_windows"] == whole.tally().windows.fields()
        first = hypothesis_life.history(req.spec(), TradingHours(EURUSD, start), start)
        assert int(detail["history"]["start_us"]) == first.start_us
