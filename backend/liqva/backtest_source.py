"""A saved run of research as the input of a backtest: its signals and the minutes after them.

Everything is only read. The signals are the entries that research has already found; nothing here
looks for new ones, so a backtest follows exactly the levels that were measured.
"""

from bisect import bisect_right
from collections.abc import Iterator, Sequence
from contextlib import closing
from dataclasses import dataclass
from datetime import datetime, timezone
import gzip
import hashlib
import json
from pathlib import Path
import sqlite3
from typing import Any

from liqva import fx_m1, hypothesis_history as history
from liqva.domain.backtest.engine import Evening, Mode, Signal
from liqva.domain.backtest.money import SWAP_NIGHTS
from liqva.domain.trade import Break, Minutes
from liqva.domain.v2 import TimeRange
from liqva.fx_calendar import zone_info
from liqva.fx_hours import TradingHours
from liqva.hypothesis_life import Quotes
from liqva.hypothesis_run import CHUNK, HypothesisRequest, loaded_data, year_range
from liqva.hypothesis_trials import RESERVED
from liqva.ingest import contained_open

DATABASE = "control.sqlite3"
SERIES = "fx-m1"
NEW_YORK = "America/New_York"


@dataclass(frozen=True)
class SavedRun:
    """What a backtest needs of a run whose every file is the one it was saved with."""

    id: str
    manifest_sha256: str
    request: HypothesisRequest
    profile: fx_m1.Profile
    signals: tuple[Signal, ...]  # With turned levels, in the order of the file.

    @property
    def sign(self) -> int:
        return 1 if self.request.direction == "long" else -1

    @property
    def spans(self) -> list[TimeRange]:
        """The periods research has counted apart."""
        req = self.request
        if req.years is None:
            return [TimeRange(int(req.start_us), int(req.end_us))]
        return [year_range(year) for year in req.years]


def _manifest_sha256(root: Path, identifier: str) -> str:
    """What the database binds a run to. It is opened for reading only."""
    path = root / DATABASE
    if not path.is_file():
        raise ValueError("backtest_store_missing")
    with closing(sqlite3.connect(f"{path.resolve().as_uri()}?mode=ro", uri=True)) as db:
        row = db.execute(
            "SELECT manifest_sha256 FROM hypothesis_runs WHERE id=?", [identifier]
        ).fetchone()
    if row is None:
        raise ValueError("backtest_unknown_run")
    return str(row[0])


def _request(root: Path, identifier: str, expected: str) -> HypothesisRequest:
    with contained_open(root, f"{history.artifact_dir(identifier)}/request.json") as handle:
        raw = handle.read(history.FILES["request.json"] + 1)
    if hashlib.sha256(raw).hexdigest() != expected:
        raise ValueError("hypothesis_artifact_corrupt")
    return HypothesisRequest.model_validate_json(raw)


def _signal(line: dict[str, Any], sign: int) -> Signal:
    """Numbers are written as text, and levels as they were quoted."""
    refused = line["reason"]
    if refused is not None:
        return Signal(line["candidate"], int(line["decision_us"]), refused=refused)
    return Signal(
        line["candidate"],
        int(line["decision_us"]),
        sign * int(line["stop"]),
        sign * int(line["target"]),
    )


def evidence(root: Path, identifier: str) -> Iterator[dict[str, Any]]:
    """The lines of a run about its entries; whoever calls it has verified the files."""
    path = f"{history.artifact_dir(identifier)}/{history.TRADES_FILE}"
    with contained_open(root, path) as raw, gzip.GzipFile(fileobj=raw, mode="rb") as lines:
        while line := lines.readline(history.LINE_LIMIT):
            yield json.loads(line)


def saved_run(root: Path, identifier: str) -> SavedRun:
    """A run from the folder of the application, or an error; the reserved year stays closed."""
    history.artifact_dir(identifier)  # Only a proper name of a run may become a path.
    sha = _manifest_sha256(root, identifier)
    hashes = history.manifest_hashes(root, identifier, sha)
    request = _request(root, identifier, hashes["request.json"])
    # Before any price is read: lines of evidence have them too.
    if int(request.end_us) > RESERVED.start_us:
        raise ValueError("backtest_reserved_period")
    if request.plan is None:
        raise ValueError("backtest_run_without_trades")
    history.verify(root, identifier, sha)
    profile, _, _ = loaded_data(root / SERIES, request)
    sign = 1 if request.direction == "long" else -1
    signals = tuple(_signal(line, sign) for line in evidence(root, identifier))
    if len({signal.id for signal in signals}) != len(signals):
        raise ValueError("backtest_repeated_signal")
    return SavedRun(identifier, sha, request, profile, signals)


def trading_hours(profile: fx_m1.Profile, spans: Sequence[TimeRange]) -> TradingHours:
    """The calendar from the first period to the last one, before anything is asked of it.

    It loads a year at a time, and a deadline that begins weeks after what it has loaded is counted
    from the wrong candle. Whoever jumps over years, as an account does, has to load them first.
    """
    hours = TradingHours(profile, spans[0].start_us)
    hours.session_end(spans[-1].end_us)
    return hours


@dataclass(frozen=True)
class Piece:
    """Time without a hole between its parts, and the signals decided in it."""

    span: TimeRange
    signals: tuple[Signal, ...]


def pieces(run: SavedRun, hours: TradingHours, mode: Mode) -> list[Piece]:
    """Research counts every year apart; an account goes on into the next one if it was chosen."""
    spans = run.spans
    if mode == "account":
        joined = spans[:1]
        for span in spans[1:]:
            if hours.between(joined[-1].end_us, span.start_us):
                joined.append(span)
            else:
                joined[-1] = TimeRange(joined[-1].start_us, span.end_us)
        spans = joined
    starts = [span.start_us for span in spans]
    parts: list[list[Signal]] = [[] for _ in spans]
    for signal in run.signals:
        place = bisect_right(starts, signal.decision_us) - 1
        if place < 0:
            raise ValueError("backtest_signal_outside_period")
        parts[place].append(signal)
    return [Piece(span, tuple(part)) for span, part in zip(spans, parts, strict=True)]


def minutes(
    run: SavedRun, quotes: Quotes, hours: TradingHours, span: TimeRange, through_close: bool
) -> Minutes:
    """The quoted minutes of a piece of time, read in parts."""
    breaks: list[tuple[int, Break]] = []

    def bars() -> Iterator[fx_m1.M1Bar]:
        for left in range(span.start_us, span.end_us, CHUNK):
            found, broken = quotes.followed(TimeRange(left, min(left + CHUNK, span.end_us)))
            breaks.extend(broken)
            yield from found

    return Minutes(run.request.spec(), hours, span.end_us, through_close, bars(), lambda: breaks)


def evenings(spans: Sequence[TimeRange]) -> list[Evening]:
    """Every 17:00 New York of some periods with the nights a swap is paid for."""
    zone = zone_info(NEW_YORK)
    found = sorted({at for s in spans for at in fx_m1.day_starts(s.start_us, s.end_us)})
    return [
        Evening(
            at,
            SWAP_NIGHTS[
                datetime.fromtimestamp(at // 1_000_000, timezone.utc).astimezone(zone).weekday()
            ],
        )
        for at in found
    ]
