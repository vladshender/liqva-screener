"""The engine of a backtest against saved trades of research: a synthetic market, every entry."""

from dataclasses import replace
import hashlib
import json

import pytest

from liqva import backtest_source, fx_study, hypothesis_history as history, hypothesis_run
from liqva.domain.v2 import TimeRange
from liqva.hypothesis_trials import RESERVED
from tests.integration.backtest_runs import differences, publish
from tests.integration.long_market import END, FVG, START, SWEEP, store, two_files
from tests.integration.test_trade_runs import YEARS, asked
from tests.integration.trade_market import EURUSD, HOLD, READY, offer, with_spread
from tests.unit.test_fx_m1 import us


@pytest.fixture(scope="module")
def market(tmp_path_factory):
    root = tmp_path_factory.mktemp("backtest")
    store(root, *(with_spread(data) for data in two_files()))
    return root


@pytest.fixture
def two_years(monkeypatch):
    for module in (hypothesis_run, backtest_source):
        monkeypatch.setattr(module, "year_range", YEARS.__getitem__)
    monkeypatch.setattr(fx_study, "MIN_COVERAGE", 50)


def shape(path):
    return {p.relative_to(path).as_posix(): p.stat().st_size for p in path.rglob("*")}


@pytest.mark.parametrize("setup", [FVG, SWEEP])
@pytest.mark.parametrize("side", ["long", "short"])
def test_every_trade_of_a_saved_run_is_repeated(market, monkeypatch, two_years, setup, side):
    offer(monkeypatch, HOLD)
    number = 10 * [FVG, SWEEP].index(setup) + 100 * (side == "long")
    seen = 0
    for place, (plan, years) in enumerate(
        ((READY[0], None), (READY[1], [2024, 2025]), (HOLD.id, [2024, 2025]))
    ):
        req = asked(market / "fx-m1", setup, side, plan, years=years)
        counts, found = differences(market, publish(market, req, number + place + 1))
        assert not found, found[:5]
        assert counts["trades"] > 20
        seen += counts["refused"]
    assert seen


def test_reading_a_run_changes_nothing_and_knows_its_years(market, two_years, monkeypatch):
    req = asked(market / "fx-m1", SWEEP, "short", READY[1], years=[2024, 2025])
    identifier = publish(market, req, 1000)
    before = shape(market)
    run = backtest_source.saved_run(market, identifier)
    hours = backtest_source.trading_hours(run.profile, run.spans)
    assert run.spans == list(YEARS.values()) and run.sign == -1
    apart = backtest_source.pieces(run, hours, "research")
    [whole] = backtest_source.pieces(run, hours, "account")
    assert [piece.span for piece in apart] == run.spans
    assert whole.span == TimeRange(START, END)
    assert whole.signals == run.signals == apart[0].signals + apart[1].signals
    assert apart[0].signals and all(s.decision_us <= us(2025, 1, 1) for s in apart[0].signals)
    # The levels are turned, so a stop is below its target for a short run too.
    taken = [signal for signal in run.signals if signal.refused is None]
    assert taken and all(signal.stop < signal.target < 0 for signal in taken)
    # A year that was not chosen in between is a hole.
    far = replace(run, request=req.model_copy(update={"years": [2023, 2025]}), signals=())
    years = {2023: TimeRange(us(2024, 11, 3, 22), us(2024, 11, 22, 22)), 2025: YEARS[2025]}
    monkeypatch.setattr(backtest_source, "year_range", years.__getitem__)
    assert len(backtest_source.pieces(far, hours, "account")) == 2
    assert shape(market) == before


def test_evenings_know_the_nights_of_a_swap():
    week = backtest_source.evenings([TimeRange(us(2025, 3, 6), us(2025, 3, 14))])
    # The clocks in New York go forward on Sunday, 9 March.
    assert [(value.time_us, value.nights) for value in week] == [
        (us(2025, 3, 4, 22), 1),
        (us(2025, 3, 5, 22), 3),
        (us(2025, 3, 6, 22), 1),
        (us(2025, 3, 7, 22), 1),
        (us(2025, 3, 8, 22), 0),
        (us(2025, 3, 9, 21), 0),
        (us(2025, 3, 10, 21), 1),
        (us(2025, 3, 11, 21), 1),
        (us(2025, 3, 12, 21), 3),
        (us(2025, 3, 13, 21), 1),
        (us(2025, 3, 14, 21), 1),
    ]


def test_a_deadline_after_a_jump_over_years_is_counted_from_its_own_day():
    spans = [
        TimeRange(us(2015, 1, 1), us(2015, 12, 31, 22)),
        TimeRange(us(2023, 1, 1), us(2023, 6, 1)),
    ]
    hours = backtest_source.trading_hours(EURUSD, spans)
    minute = 60_000_000
    # A Wednesday in March: twelve candles of five minutes are an hour.
    assert hours.end_of(us(2023, 3, 15, 10), 12, 5 * minute) == us(2023, 3, 15, 11)
    # On a Friday the rest is counted after the weekend; summer time has begun in New York only.
    assert hours.end_of(us(2023, 3, 17, 20, 30), 12, 5 * minute) == us(2023, 3, 19, 22, 30)


@pytest.fixture
def damaged(tmp_path):
    root = tmp_path / "data"
    store(root, with_spread(two_files()[0]))
    end = us(2024, 12, 13, 22)
    return root, publish(root, asked(root / "fx-m1", end=end))


def test_a_run_that_is_not_what_was_saved_is_refused(damaged):
    root, identifier = damaged
    directory = root / history.artifact_dir(identifier)
    assert backtest_source.saved_run(root, identifier).signals
    for name in ("trades.jsonl.gz", "request.json", "result.json", "manifest.json"):
        path = directory / name
        kept = path.read_bytes()
        path.write_bytes(kept[:-1] + bytes([kept[-1] ^ 1]))
        with pytest.raises(ValueError, match="hypothesis_artifact"):
            backtest_source.saved_run(root, identifier)
        path.write_bytes(kept)
    with pytest.raises(ValueError, match="backtest_unknown_run"):
        backtest_source.saved_run(root, "10000000-0000-4000-8000-000000000000")
    for name in ("../../x", "", identifier.upper() + "x"):
        with pytest.raises(ValueError):
            backtest_source.saved_run(root, name)
    with pytest.raises(ValueError, match="backtest_store_missing"):
        backtest_source.saved_run(root / "hypotheses", identifier)


def test_the_comparison_sees_one_wrong_number(damaged, monkeypatch):
    root, identifier = damaged
    counts, found = differences(root, identifier)
    assert counts["trades"] and not found
    read = backtest_source.evidence

    def wrong(field, more):
        def lines(*args):
            changed = False
            for line in read(*args):
                if line["reason"] is None and line["net"]["points"] is not None and not changed:
                    place = line["net"] if field in line["net"] else line
                    place[field], changed = str(int(place[field]) + more), True
                yield line

        return lines

    for field, more in (("points", 1), ("price", -1), ("minute_us", 60_000_000), ("nights", 1)):
        monkeypatch.setattr(backtest_source, "evidence", wrong(field, more))
        assert differences(root, identifier)[1]


def test_a_run_without_a_plan_has_no_trades(tmp_path):
    store(tmp_path, with_spread(two_files()[0]))
    end = us(2024, 12, 13, 22)
    identifier = publish(tmp_path, asked(tmp_path / "fx-m1", plan=None, end=end))
    with pytest.raises(ValueError, match="backtest_run_without_trades"):
        backtest_source.saved_run(tmp_path, identifier)


def test_the_reserved_year_is_refused_before_any_price(damaged, monkeypatch):
    """Not even the evidence is opened: it has prices too. The end itself is still allowed."""
    root, identifier = damaged
    directory = root / history.artifact_dir(identifier)
    request = json.loads((directory / "request.json").read_bytes())

    def told(end_us):
        raw = json.dumps({**request, "start_us": str(end_us - 10**9 * 3600), "end_us": str(end_us)})
        sha = hashlib.sha256(raw.encode()).hexdigest()
        (directory / "request.json").write_bytes(raw.encode())
        monkeypatch.setattr(history, "manifest_hashes", lambda *args: {"request.json": sha})

    def never(*args, **options):
        raise AssertionError("prices were read")

    for name in ("evidence", "loaded_data"):
        monkeypatch.setattr(backtest_source, name, never)
    monkeypatch.setattr(history, "verify", never)
    hour = 3_600_000_000
    told(RESERVED.start_us + hour)
    with pytest.raises(ValueError, match="backtest_reserved_period"):
        backtest_source.saved_run(root, identifier)
    told(RESERVED.start_us)
    with pytest.raises(AssertionError, match="prices were read"):
        backtest_source.saved_run(root, identifier)
