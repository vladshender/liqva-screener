"""Which random candles an entry gets: a plain recount, and what may and may not change them."""

from dataclasses import replace
import json
from random import Random

import pytest

from liqva.domain import hypothesis_comparison as comparison
from liqva.domain.hypothesis_comparison import DAY, HOUR, compare
from liqva.domain.v2 import TimeRange
from tests.unit.test_hypothesis import BASE, STEP
from tests.unit.test_hypothesis_comparison import chosen, made, market, walk
from tests.unit.test_hypothesis_pooled import PROFILE, below, named

DAYS = 16


def scene(name, **options):
    rng = Random(name)
    candles, picks = walk(rng, DAYS), chosen(rng, DAYS)
    series, rows, period = market(candles)
    return made(series, rows, picks, **options), rows, period


@pytest.fixture
def drawn(monkeypatch):
    """The sets a comparison really used, as starts of candles by the start of the entry."""
    original = comparison.random_candles

    def ask(result, rows, period):
        sets = {}

        def record(identity, bar_us, pool, *rest):
            found = original(identity, bar_us, pool, *rest)
            starts = [rows[i].event_time_us for i in found]
            assert sets.setdefault(bar_us, starts) == starts
            return found

        monkeypatch.setattr(comparison, "random_candles", record)
        value = compare(result, rows, period)
        monkeypatch.setattr(comparison, "random_candles", original)
        assert value["random"]["reached_share"]["denominator"] == 100 * value["compared"]
        return sets

    return ask


def without(rows, *gone):
    return [row for row in rows if row.event_time_us not in gone]


def recount(instrument, period, usable, entry):
    """The rule in plain words: any day of the period, any candle of the hour, until a hundred."""
    first, last = period.start_us // DAY, (period.end_us - 1) // DAY
    hour = entry % DAY // HOUR
    grid = [
        day * DAY + hour * HOUR + slot * STEP
        for day in range(first, last + 1)
        for slot in range(12)
    ]
    identity = named(
        "hypothesis-comparison", PROFILE, instrument, 300, period.start_us, period.end_us
    )
    found = []
    for place in below(len(grid), identity, "random-candle", str(entry)):
        if grid[place] in usable and grid[place] != entry and grid[place] not in found:
            found.append(grid[place])
        if len(found) == 100:
            return found


@pytest.mark.parametrize("edges", [(0, 0), (7 * HOUR + 3 * STEP, 5 * HOUR - 2 * STEP)])
def test_sets_equal_a_plain_recount(drawn, edges):
    result, rows, whole = scene("recount")
    gone = set(Random("holes").sample([row.event_time_us for row in rows], 300))
    rows = without(rows, *gone)
    period = TimeRange(whole.start_us + edges[0], whole.end_us - edges[1])
    usable = {
        row.event_time_us
        for row in rows
        if period.start_us <= row.event_time_us and row.event_time_us + STEP <= period.end_us
    }
    sets = drawn(result, rows, period)
    assert len(sets) > 80
    for entry, found in sets.items():
        assert found == recount("synthetic", period, usable, entry)
        assert len(set(found)) == 100 and entry not in found and usable.issuperset(found)
        assert {start % DAY // HOUR for start in found} == {entry % DAY // HOUR}


def test_neither_the_revision_nor_the_rules_change_the_choice(drawn):
    result, rows, period = scene("same")
    sets = drawn(result, rows, period)
    text = json.dumps(compare(result, rows, period))
    other = replace(
        rows[0].series.dataset, series_id="other", revision_id="r2", manifest_sha256="1" * 64
    )
    series = replace(rows[0].series, dataset=other)
    moved = replace(result, source_id="another source", series=(series,))
    again = [replace(row, series=series) for row in rows]
    assert json.dumps(compare(moved, again, period)) == text
    # The same entry candles with another direction, targets, stops and window.
    places = [(event.event_time_us - BASE) // STEP for event in result.events if event.target]
    picks = [(i, 45, 31) for i in sorted(set(places))]
    short = made(rows[0].series, rows, picks, direction="short", target_bars=40)
    assert drawn(short, rows, period) == sets


def test_the_instrument_and_the_period_change_the_choice(drawn):
    result, rows, period = scene("other")
    sets = drawn(result, rows, period)
    series = replace(
        rows[0].series, dataset=replace(rows[0].series.dataset, instrument_id="another")
    )
    moved = replace(result, series=(series,))
    pound = drawn(moved, [replace(row, series=series) for row in rows], period)
    shorter = drawn(result, rows, TimeRange(period.start_us, period.end_us - STEP))
    for changed in (pound, shorter):
        assert changed.keys() == sets.keys()
        assert all(changed[entry] != found for entry, found in sets.items())


def test_a_lost_candle_changes_only_the_entries_that_had_it(drawn):
    result, rows, period = scene("lost")
    sets = drawn(result, rows, period)
    entries = set(sets)
    # A candle somebody drew and which is not an entry itself.
    lost = next(start for found in sets.values() for start in found if start not in entries)
    after = drawn(result, without(rows, lost), period)
    assert after.keys() == entries
    touched = {entry for entry, found in sets.items() if lost in found}
    assert touched and {e for e in entries if after[e] != sets[e]} == touched
    assert touched != {e for e in entries if e % DAY // HOUR == lost % DAY // HOUR}
    for entry in touched:
        kept = [start for start in sets[entry] if start != lost]
        # One more is drawn at the end; every other candle stays in its place.
        assert after[entry][:99] == kept and after[entry][99] not in sets[entry]
