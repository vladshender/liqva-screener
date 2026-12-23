"""The reserved year, the only way into it, and what the saved runs have already tried."""

from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass
from datetime import datetime, timezone
from decimal import Decimal
import hashlib
import json
from typing import Any

from liqva import fx_m1
from liqva import hypothesis_history as history
from liqva.domain.setups import DEFAULT, SETUPS
from liqva.domain.v2 import TimeRange
from liqva.hypothesis_run import year_range
from liqva.ingest import contained_open
from liqva.storage import Store

# One period for every FX pair, because the pairs move together. Not a setting: another
# period is another version, decided by the product owner.
HOLDOUT = "fx-holdout-2026-v1"
RESERVED = TimeRange(1_767_225_600_000_000, 1_798_761_600_000_000)  # 2026-01-01 .. 2027-01-01
# The market and a yearly MT5 file end at 17:00 New York; the last two hours stay reserved.
FINAL = TimeRange(RESERVED.start_us, RESERVED.end_us - 2 * fx_m1.HOUR_US)


def _whole(spans: list[tuple[int, int]], sessions: tuple[TimeRange, ...]) -> bool:
    return all(
        any(first <= session.start_us and session.end_us <= end for first, end in spans)
        for session in sessions
    )


def covers(profile: fx_m1.Profile, loaded: list[TimeRange], period: TimeRange) -> bool:
    """Every trading session of the period is loaded, up to edge minutes that had no ticks."""
    spans = [fx_m1.coverage(profile, span.start_us, span.end_us) for span in loaded]
    return _whole(spans, fx_m1.sessions(profile, period))


def loaded_years(profile: fx_m1.Profile, loaded: list[TimeRange]) -> dict[int, bool]:
    """Every calendar year with any trading data, and whether all of its sessions are loaded."""
    spans = [fx_m1.coverage(profile, span.start_us, span.end_us) for span in loaded]
    found: dict[int, bool] = {}
    if not spans:
        return found
    first, last = (
        datetime.fromtimestamp(edge // 1_000_000, timezone.utc).year
        for edge in (min(s for s, _ in spans), max(e for _, e in spans))
    )
    for year in range(first, last + 1):
        period = year_range(year)
        near = [s for s in spans if s[0] < period.end_us and period.start_us < s[1]]
        sessions = fx_m1.sessions(profile, period) if near else ()
        if any(
            s < session.end_us and session.start_us < e for session in sessions for s, e in near
        ):
            found[year] = _whole(near, sessions)
    return found


READERS = 8
INTERVALS = ("above_zero", "below_zero", "includes_zero", "no_interval")


def interval(comparison: dict[str, Any] | None) -> str:
    """Where the exact 95% interval lies; an edge at zero still includes it."""
    if comparison is None or comparison["difference_ci_low_pp"] is None:
        return "no_interval"
    if Decimal(comparison["difference_ci_low_pp"]) > 0:
        return "above_zero"
    return "below_zero" if Decimal(comparison["difference_ci_high_pp"]) < 0 else "includes_zero"


@dataclass(frozen=True)
class Attempt:
    """What one saved run tried."""

    setup: str
    final_of: str | None
    # The instrument and the setup with its side, timeframe and resolved parameters.
    # The source, its revision and the period do not make another variant.
    variant: tuple[str, str]
    # Two time stamps, or the list of years: a run on several years is one check.
    period: tuple[str, ...]
    interval: str

    @classmethod
    def of(cls, value: dict[str, Any]) -> "Attempt":
        request = value["request"]
        return cls(
            request.get("setup", DEFAULT),
            request.get("final_of"),
            (history.instrument_symbol(value), value["spec_id"]),
            tuple(map(str, request.get("years", ()))) or (request["start_us"], request["end_us"]),
            interval(value.get("comparison")),
        )


class Attempts:
    """Every saved run, read once: a verified file never changes."""

    def __init__(self, store: Store) -> None:
        self.store = store
        self.known: dict[tuple[str, str], Attempt] = {}

    def saved(self) -> list[tuple[str, Attempt | None]]:
        """Oldest first; None is a damaged result."""
        with self.store.db() as db:
            rows = db.execute(
                "SELECT id,manifest_sha256 FROM hypothesis_runs ORDER BY created_us,id"
            ).fetchall()
        fresh = [row for row in rows if (row[0], row[1]) not in self.known]
        if len(fresh) > 1:
            # Opening a contained file safely is slow on Windows, and it is waiting, not work.
            with ThreadPoolExecutor(READERS) as pool:
                list(pool.map(lambda row: self._read(row[0], row[1]), fresh))
        return [(row[0], self._read(row[0], row[1])) for row in rows]

    def _read(self, identifier: str, sha: str) -> Attempt | None:
        key = identifier, sha
        if key not in self.known:
            try:
                self.known[key] = Attempt.of(history.saved_result(self.store.root, identifier, sha))
            except (KeyError, OSError, TypeError, ValueError):
                return None
        return self.known[key]

    def final_run(self, variant: tuple[str, str]) -> str | None:
        for identifier, attempt in self.saved():
            if attempt and attempt.final_of is not None and attempt.variant == variant:
                return identifier
        return None

    def summary(self) -> dict[str, Any]:
        """How many variants and checks were tried, and what their intervals said.

        A check is a variant on a period. Repeating it, on a newer revision or on ticks too,
        adds nothing: the newest readable result stands for it. Final checks are counted apart.
        """
        checks: dict[tuple[tuple[str, str], tuple[str, ...]], Attempt] = {}
        finals: list[str] = []
        unreadable = 0
        for _, attempt in self.saved():
            if attempt is None:
                unreadable += 1
            elif attempt.final_of is not None:
                finals.append(attempt.setup)
            else:
                checks[attempt.variant, attempt.period] = attempt
        found = [attempt.setup for attempt in checks.values()] + finals

        def count(setup: str | None) -> dict[str, int]:
            rows = [a for a in checks.values() if setup in (None, a.setup)]
            return {
                "variants": len({a.variant for a in rows}),
                "checks": len(rows),
                **{name: sum(a.interval == name for a in rows) for name in INTERVALS},
                "finals": sum(setup in (None, name) for name in finals),
            }

        return {
            # A setup this version no longer has keeps its attempts.
            "setups": [{"setup": key, **count(key)} for key in dict.fromkeys([*SETUPS, *found])],
            "total": {**count(None), "unreadable": unreadable},
        }

    def final_rank(self, identifier: str, setup: str) -> int:
        """The place of a final check among those of its setup, for every pair, side and timeframe.

        A damaged earlier check still counts: its year was seen. The job keeps the hash of
        its request, so the request alone proves what was checked.
        """
        rank = 0
        for run, attempt in self.saved():
            if attempt is None:
                request = self._request(run)
                rank += "final_of" in request and request.get("setup", DEFAULT) == setup
            else:
                rank += attempt.final_of is not None and attempt.setup == setup
            if run == identifier:
                break
        return rank

    def _request(self, identifier: str) -> dict[str, Any]:
        with self.store.db() as db:
            row = db.execute(
                "SELECT body_hash FROM hypothesis_jobs WHERE id=?", (identifier,)
            ).fetchone()
        try:
            path = history.artifact_dir(identifier) + "/request.json"
            with contained_open(self.store.root, path) as handle:
                raw = handle.read(history.FILES["request.json"] + 1)
            if row is None or hashlib.sha256(raw).hexdigest() != row[0]:
                return {}
            value: dict[str, Any] = json.loads(raw)
            return value
        except (OSError, ValueError):
            return {}
