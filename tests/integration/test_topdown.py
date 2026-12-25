"""Layers of context on a synthetic market: a recount of minutes, years, the future and storage."""

from collections import Counter
from datetime import datetime, timezone
from decimal import Decimal
from random import Random

import pytest

from liqva import fx_m1, fx_study, hypothesis_context, hypothesis_run
from liqva.domain.hypothesis_comparison import Sample
from liqva.domain.v2 import TimeRange
from liqva.hypothesis_history import CONTEXT_FILE
from liqva.hypothesis_run import compute
from liqva.hypothesis_years import compute_years
from tests.integration.long_market import FVG, SWEEP, export, request, store
from tests.integration.test_calendar_setups import (
    END,
    HOLE,
    START,
    YEARS,
    exported,  # noqa: F401
    market,  # noqa: F401
    part,
    tide,
)
from tests.integration.test_long_life import lines
from tests.unit import context_reference, long_life_reference
from tests.unit.long_life_reference import DAY, MONTH
from tests.unit.test_fx_m1 import EURUSD, MIN, us

DAY_US = DAY * 1_000_000
H4 = 14_400
EASY = {"swing_left": 1, "swing_right": 1, "target_bars": 300}
RULES = {FVG: {**EASY, "wick_denominator": 50}, SWEEP: EASY}


def layer(tf, condition, bars=None):
    value = {"timeframe_s": tf, "condition": condition}
    return value if bars is None else {**value, "bars": bars}


def run(root, directory, req):
    directory.mkdir(parents=True)
    detail = (compute if req.years is None else compute_years)(root, req, directory)
    return detail, lines(directory, CONTEXT_FILE) if req.context else []


class Minutes:
    """Every minute of the data once, for rows of any timeframe and side."""

    def __init__(self, root, req, first, end):
        self.first, self.end = first, end
        with fx_m1.reader(root) as reader:
            revision = reader.revision(req.series_id, req.revision_id)
            self.present, self.status, self.final = {}, {}, {}
            for present, status, final in (
                fx_m1.minute_statuses(
                    EURUSD,
                    TimeRange(at, min(at + 300 * DAY_US, end)),
                    reader.loaded(revision),
                    lambda bounds: reader.minutes(revision, bounds),
                    stable_release=True,
                )
                for at in range(first, end, 300 * DAY_US)
            ):
                self.present |= present
                self.status |= status
                self.final |= final
        self.quotes = {m: (b.open, b.high, b.low, b.close) for m, b in self.present.items()}
        spans = fx_m1.sessions(EURUSD, TimeRange(first - 40 * DAY_US, end + 40 * DAY_US))
        self.sessions = [(s.start_us, s.end_us) for s in spans]

    def rows(self, tf, direction):
        days = [datetime.fromtimestamp(v // 1_000_000, timezone.utc).date() for v in self.span]
        line = [e for e in context_reference.edges(tf, *days) if self.first <= e <= self.end]
        return long_life_reference.read(
            line, self.quotes, self.status, self.final, direction, tf >= DAY
        )

    @property
    def span(self):
        return self.first, self.end


def recounted(minutes, req, evidence):
    """The state and the reason of every entry once more, from the minutes."""
    long = req.direction == "long"
    asked = []
    for item in req.context:
        rows = minutes.rows(item.timeframe_s, req.direction)
        grid = context_reference.trading(item.timeframe_s, *minutes.span, minutes.sessions)
        asked.append((item, rows, grid))
    seen = Counter()
    for line in evidence:
        price = int(Decimal(line["price"]).scaleb(5)) * (1 if long else -1)
        for (item, rows, grid), told in zip(asked, line["layers"], strict=True):
            question = context_reference.Question(
                item.timeframe_s, rows, grid, int(line["decision_us"]), price
            )
            state, why = getattr(question, item.condition)(item.bars)
            assert told["state"] == state, (item, line)
            seen[item.timeframe_s, item.condition, state] += 1
            assert all(int(c["available_at_us"]) <= question.decision for c in told["candles"])
            if why is None:
                continue
            (first, last), values = why
            named = [int(c["start_us"]) for c in told["candles"]]
            assert (named[0], named[-1]) == (first, last)
            shown = (
                [
                    told["levels"][side]
                    for side in (("lower", "upper") if long else ("upper", "lower"))
                ]
                if "levels" in told
                else [c["close"] for c in told["candles"]]
            )
            sign = 1 if long else -1
            assert tuple(sign * int(Decimal(v).scaleb(5)) for v in shown) == values
            by_start = {row.start: row for row in rows}
            for candle in told["candles"]:
                row = by_start[int(candle["start_us"])]
                assert (row.end, row.release) == (
                    int(candle["end_us"]),
                    int(candle["available_at_us"]),
                )
    return seen


# Setup, entry, period and layers. September has the hole; the clocks change in November and March.
RECOUNTED = [
    (300, 300, us(2024, 9, 8, 21), us(2024, 11, 15, 22), [layer(H4, "fvg_zone")]),
    (300, 300, us(2024, 9, 8, 21), us(2024, 11, 15, 22), [layer(H4, "trend")]),
    (3600, 3600, us(2024, 9, 8, 21), END, [layer(DAY, "fvg_zone")]),
    (3600, 3600, us(2024, 9, 8, 21), END, [layer(DAY, "trend", 5)]),
    (3600, 3600, START, END, [layer(MONTH, "fvg_zone"), layer(DAY, "trend")]),
    (3600, 900, us(2024, 11, 1), END, [layer(MONTH, "trend", 2), layer(DAY, "fvg_zone", 3)]),
    (60, 60, us(2024, 9, 9), us(2024, 9, 13, 21), [layer(900, "fvg_zone"), layer(300, "trend")]),
]


@pytest.mark.parametrize("number", range(len(RECOUNTED)))
def test_states_agree_with_a_recount_of_minutes(market, tmp_path, monkeypatch, number):  # noqa: F811
    monkeypatch.setattr(fx_study, "MIN_COVERAGE", 50)
    zone, entry, start, end, context = RECOUNTED[number]
    seen, minutes = Counter(), None
    # Neighbouring cases take the other side of each setup.
    for setup, side in zip((FVG, SWEEP), ("long", "short") if number % 2 else ("short", "long")):
        base = dict(setup=setup, direction=side, parameters=RULES[setup])
        plain = request(market, zone, entry, start, end, **base)
        req = request(market, zone, entry, start, end, context=context, **base)
        out = tmp_path / f"{setup}-{side}"
        detail, evidence = run(market, out / "with", req)
        # The cases know nothing of the layers.
        alone, _ = run(market, out / "without", plain)
        names = ("events.jsonl",)
        assert [(out / "with" / n).read_bytes() for n in names] == [
            (out / "without" / n).read_bytes() for n in names
        ]
        assert {k: v for k, v in detail.items() if k not in ("context", "request")} == {
            k: v for k, v in alone.items() if k != "request"
        }
        assert len(evidence) == detail["comparison"]["entries"] == detail["context"]["entries"]
        entered = [e["candidate"] for e in lines(out / "with") if e["state"] == "tracking"]
        assert [line["candidate"] for line in evidence] == entered
        if minutes is None:
            months = any(item["timeframe_s"] == MONTH for item in context)
            first = us(2023, 5, 1) if months else start - (60 if zone > 60 else 4) * DAY_US
            minutes = Minutes(market, req, first, end)
        seen += recounted(minutes, req, evidence)
        for place, told in enumerate(detail["context"]["layers"]):
            by_state = Counter(line["layers"][place]["state"] for line in evidence)
            assert {s: g["entries"] for s, g in told["groups"].items()} == {
                s: by_state[s] for s in ("match", "other", "unknown")
            }
    for item in context:
        tf, name = item["timeframe_s"], item["condition"]
        # The hole of September is met by a period that has it, and by months long after it.
        expected = {"match", "other"}
        if start < HOLE.start_us or tf == MONTH:
            expected |= {"unknown"}
        if (tf, name) == (MONTH, "fvg_zone"):
            # Six months of life reach over the first loaded month from any entry here.
            expected -= {"other"}
        assert {state for *key, state in seen if key == [tf, name]} == expected


def without_keys(evidence, until):
    return [
        {k: v for k, v in line.items() if k != "candidate"}
        for line in evidence
        if int(line["decision_us"]) <= until
    ]


def test_no_later_minute_changes_a_state_or_its_evidence(tmp_path):
    """The future is replaced inside a candle, at its very end and inside a silence over it."""
    loaded = TimeRange(us(2025, 2, 23, 22), us(2025, 3, 21, 21))
    rng, skip = Random(5), set()
    for day in range(23):  # Silence over the end of a candle of four hours.
        for hour in (1, 5):
            edge = loaded.start_us + day * DAY_US + hour * 4 * 60 * MIN - rng.randrange(1, 9) * MIN
            skip |= set(range(edge, edge + rng.randrange(3, 13) * MIN, MIN))
    begins = us(2025, 3, 10)
    context = [layer(H4, "fvg_zone"), layer(900, "trend", 3)]

    def seen(name, content):
        root = store(tmp_path / name, content)
        found = []
        for setup, side in ((FVG, "short"), (SWEEP, "long")):
            rules = dict(setup=setup, direction=side, parameters=RULES[setup])
            req = request(root, 300, 300, begins, loaded.end_us, context=context, **rules)
            found.append(run(root, tmp_path / name / side, req)[1])
        return found

    whole = export(loaded, seed=6, skip=skip, drift=tide).split(b"\r\n")
    full = seen("full", part(whole, loaded.start_us, loaded.end_us))
    decisions = [int(line["decision_us"]) for line in full[1]]
    moments = [decisions[len(decisions) // 2], us(2025, 3, 13, 14, 2)]
    # The very end of a large candle that some entry of the first setup was decided at.
    moments += [us(2025, 3, 12, 21), us(2025, 3, 18, 13)]
    for number, moment in enumerate(moments):
        other = export(loaded, seed=100 + number, start=112_000).split(b"\r\n")
        later = moment + rng.choice((0, 1, 6)) * MIN  # The next minutes may be missing too.
        future = part(other, later, loaded.end_us).split(b"\r\n", 1)[1]
        changed = seen(str(number), part(whole, loaded.start_us, moment) + future)
        for before, after in zip(full, changed, strict=True):
            kept = without_keys(before, moment)
            assert kept and kept == without_keys(after, moment)
        assert any(
            without_keys(before, loaded.end_us) != without_keys(after, loaded.end_us)
            for before, after in zip(full, changed)
        )


def layered(root, *, start, end, years=None, context=None, setup=FVG, side="long"):
    extra = {} if years is None else {"years": years}
    return request(
        root,
        3600,
        900,
        start,
        end,
        setup=setup,
        direction=side,
        parameters=RULES[setup],
        context=context or [layer(DAY, "fvg_zone", 5), layer(H4, "trend", 3)],
        **extra,
    )


def test_years_are_added_and_one_file_keeps_their_evidence(market, tmp_path, monkeypatch):  # noqa: F811
    monkeypatch.setattr(hypothesis_run, "year_range", YEARS.__getitem__)
    monkeypatch.setattr(fx_study, "MIN_COVERAGE", 50)
    edges = {"start": YEARS[2023].start_us, "end": YEARS[2025].end_us}
    req = layered(market, years=[2023, 2024, 2025], **edges)
    total, evidence = run(market, tmp_path / "years", req)
    again, _ = run(market, tmp_path / "again", req)
    assert again == total
    names = {p.name for p in (tmp_path / "years").iterdir()}
    assert names == {"result.json", CONTEXT_FILE, *(f"events-{y}.jsonl.gz" for y in YEARS)}
    for name in names:
        assert (tmp_path / "years" / name).read_bytes() == (tmp_path / "again" / name).read_bytes()
    parts, told = [], []
    for year, row in zip(req.years, total["years"], strict=True):
        alone, own = run(market, tmp_path / str(year), req.of_year(year))
        told += own
        saved = {
            k: v for k, v in alone["context"].items() if k not in ("entries", "evidence_sha256")
        }
        assert row["context"] == saved
        parts.append(row["context"])
    assert told == evidence
    # The history of the first year is loaded before it, so nothing there is unknown.
    assert parts[0]["layers"][0]["groups"]["unknown"]["entries"] == 0
    assert total["context"]["entries"] == len(evidence) == total["comparison"]["entries"]
    divided = [(p["layers"][0], p["layers"][1], p["both"]) for p in (total["context"], *parts)]
    for whole, *rows in zip(*divided, strict=True):
        for state, group in whole["groups"].items():
            for key in ("entries", "compared"):
                assert group[key] == sum(r["groups"][state][key] for r in rows)
            for side in ("setup", "random"):
                for end, count in group[side]["terminal"].items():
                    assert count == sum(r["groups"][state][side]["terminal"][end] for r in rows)
        if "candles" in whole:
            assert whole["candles"] == {
                name: sum(r["candles"][name] for r in rows) for name in whole["candles"]
            }
    # Both layers together, from the states of each.
    states = Counter(tuple(x["state"] for x in line["layers"]) for line in evidence)
    both = Counter()
    for pair, count in states.items():
        name = "unknown" if "unknown" in pair else "match" if set(pair) == {"match"} else "other"
        both[name] += count
    groups = total["context"]["both"]["groups"]
    assert {state: group["entries"] for state, group in groups.items()} == {
        state: both[state] for state in groups
    }


def test_groups_that_do_not_make_up_the_whole_are_never_saved(market, tmp_path, monkeypatch):  # noqa: F811
    monkeypatch.setattr(fx_study, "MIN_COVERAGE", 50)
    make, real, divided = hypothesis_context._empty, Sample.record, []

    def noted(measure):
        groups = make(measure)
        divided.extend(groups.values())
        return groups

    def twice(self, entry, random):
        real(self, entry, random)
        if any(self is group for group in divided):
            self.setup["reached"] += 1

    monkeypatch.setattr(hypothesis_context, "_empty", noted)
    monkeypatch.setattr(Sample, "record", twice)
    req = layered(market, start=us(2024, 11, 1), end=us(2024, 12, 20, 22))
    with pytest.raises(ValueError, match="hypothesis_context_mismatch"):
        run(market, tmp_path / "run", req)
    assert not (tmp_path / "run" / "result.json").exists()


def test_a_layer_is_the_same_alone_and_next_to_another(market, tmp_path, monkeypatch):  # noqa: F811
    monkeypatch.setattr(fx_study, "MIN_COVERAGE", 50)
    edges = {"start": us(2024, 11, 1), "end": us(2025, 3, 1)}
    pair = [layer(DAY, "fvg_zone", 5), layer(H4, "trend", 3)]
    both, _ = run(market, tmp_path / "both", layered(market, context=pair, **edges))
    for number, item in enumerate(pair):
        alone, _ = run(market, tmp_path / str(number), layered(market, context=[item], **edges))
        assert alone["context"]["layers"] == [both["context"]["layers"][number]]
        assert "both" not in alone["context"]


def test_older_data_that_no_layer_needs_change_nothing(exported, tmp_path, monkeypatch):  # noqa: F811
    """And without the older data that it needs a layer says so."""
    monkeypatch.setattr(fx_study, "MIN_COVERAGE", 50)
    begins, ends = us(2025, 2, 2, 22), us(2025, 2, 28, 22)
    pieces = (us(2025, 1, 26, 22), us(2024, 12, 1, 22), us(2024, 10, 6, 21))
    found = []
    for number, since in enumerate(pieces):
        root = store(tmp_path / str(number), part(exported, since, ends))
        req = layered(root, start=begins, end=ends, context=[layer(DAY, "trend", 10)])
        detail, evidence = run(root, tmp_path / str(number) / "run", req)
        found.append(without_keys(evidence, ends))
        unknown = detail["context"]["layers"][0]["groups"]["unknown"]["entries"]
        assert (unknown > 0) == (number == 0)
    short, enough, more = found
    assert enough == more
    for line, whole in zip(short, enough, strict=True):
        if line["layers"][0]["state"] == "unknown":
            assert line["layers"][0]["reason"] == "not_loaded"
        else:
            assert line == whole
