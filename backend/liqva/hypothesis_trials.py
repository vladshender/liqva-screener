"""The reserved year, the only way into it, and what the saved runs have already tried."""

from collections.abc import Iterable
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass, fields
from datetime import datetime, timezone
import hashlib
import json
import zlib
from typing import Any, Literal

from liqva import fx_m1
from liqva import hypothesis_history as history
from liqva.domain.setups import DEFAULT, SETUPS
from liqva.domain.trade_statistics import difference, place
from liqva.domain.v2 import TimeRange
from liqva.hypothesis_context import divisions
from liqva.hypothesis_run import ActiveSeries, HypothesisRequest, year_range
from liqva.hypothesis_twins import Period, Totals, Variant, prints, totals, twins
from liqva.ingest import contained_open
from liqva.storage import Store

# One period for every FX pair, because the pairs move together. Not a setting: another
# period is another version, decided by the product owner.
HOLDOUT = "fx-holdout-2026-v1"
RESERVED = TimeRange(1_767_225_600_000_000, 1_798_761_600_000_000)  # 2026-01-01 .. 2027-01-01
# The market and a yearly MT5 file end at 17:00 New York; the last two hours stay reserved.
FINAL = TimeRange(RESERVED.start_us, RESERVED.end_us - 2 * fx_m1.HOUR_US)


def reserved(end_us: int) -> bool:
    """Whether a period that ends here reaches the reserved year or anything after it.

    The one rule for FX everywhere; a period may end exactly where the year starts.
    """
    return end_us > RESERVED.start_us


def reserved_message() -> str:
    year = datetime.fromtimestamp(RESERVED.start_us // 1_000_000, timezone.utc).year
    return (
        f"{year} рік відкладено для фінальної перевірки. "
        f"Виберіть кінець періоду не пізніше 31.12.{year - 1}."
    )


def is_final(req: HypothesisRequest) -> bool:
    """Whether a request is a final check on its one allowed period."""
    period = int(req.start_us), int(req.end_us)
    return req.final_of is not None and period == (FINAL.start_us, FINAL.end_us)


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
# Told in R by the trades of a plan, told any other way, or not readable at all.
Told = Literal["r", "other", "damaged"]
INTERVALS = ("above_zero", "below_zero", "includes_zero", "no_interval")


def interval(comparison: dict[str, Any] | None) -> str:
    """Where the exact 95% interval lies; an edge at zero still includes it."""
    if comparison is None:
        return "no_interval"
    return place(comparison["difference_ci_low_pp"], comparison["difference_ci_high_pp"])


def main_interval(value: dict[str, Any]) -> str:
    """Of the main number of a run or of a group: the share of targets, or R after the spread."""
    if "net" not in value:
        return interval(value)
    found = difference(value)
    return place(found["difference_ci_low_r"], found["difference_ci_high_r"])


@dataclass(frozen=True)
class Attempt:
    """One interval that a saved run showed: of its setup, and of every layer of context."""

    setup: str
    final_of: str | None
    # The instrument and the setup with its side, timeframe and resolved parameters, then the
    # plan with its own and the hours of entries, if there are any.
    # Layers of context follow them: the setup where they are met is a variant of its own.
    # The source, its revision and the period do not make another variant.
    variant: tuple[str, ...]
    # Two time stamps, or the list of years: a run on several years is one check.
    period: tuple[str, ...]
    interval: str
    direction: str
    planned: bool  # Whether it is told by trades of a plan.
    data: tuple[str, ...]  # The series and its revision.
    totals: Totals | None = None  # Of its trades, if there are any.

    @property
    def symbol(self) -> str:
        return self.variant[0]

    @classmethod
    def of(cls, value: dict[str, Any]) -> tuple["Attempt", ...]:
        """The setup alone comes first: an ordinary run on the same period is the same attempt."""
        request, context = value["request"], value.get("context")

        def names(layers: Iterable[dict[str, Any]]) -> list[str]:
            return [f"{x['timeframe_s']}|{x['condition']}|{x['bars']}" for x in layers]

        alone: tuple[str, ...] = history.instrument_symbol(value), value["spec_id"]
        if "plan" in request:
            numbers = json.dumps(request["plan"]["parameters"], sort_keys=True)
            alone = (*alone, f"plan|{request['plan']['id']}|{numbers}")
        if "hours" in request:
            hours = request["hours"]
            alone = (*alone, f"hours|{hours['city']}|{hours['start']}|{hours['end']}")
        if "context_required" in request:
            # The entries of the group that meets the same layers in a run that divides them.
            alone = (*alone, *names(request["context"]))
        counted = value.get("trades") or value.get("comparison")
        planned = "plan" in request
        shown = [(alone, "no_interval" if counted is None else main_interval(counted), counted)]
        for layers, groups in divisions(context) if context else ():
            met = groups["match"]
            shown.append(((*alone, *names(layers)), main_interval(met), met))
        return tuple(
            cls(
                request.get("setup", DEFAULT),
                request.get("final_of"),
                variant,
                tuple(map(str, request.get("years", ())))
                or (request["start_us"], request["end_us"]),
                where,
                request["direction"],
                planned,
                tuple(request[f.name] for f in fields(ActiveSeries)),
                totals(told) if planned else None,
            )
            for variant, where, told in shown
        )


def _told(shown: tuple[Attempt, ...] | None) -> Told:
    return "damaged" if not shown else "r" if shown[0].planned else "other"


def _fits(shown: tuple[Attempt, ...] | None, setup: str | None, symbol: str | None) -> bool:
    if not shown:
        return setup is None and symbol is None
    return setup in (None, shown[0].setup) and symbol in (None, shown[0].symbol)


class Attempts:
    """Every saved run, read once: a verified file never changes."""

    def __init__(self, store: Store) -> None:
        self.store = store
        self.known: dict[tuple[str, str], tuple[Attempt, ...]] = {}
        self.trades: dict[str, tuple[str, ...]] = {}  # Read only where twins are possible.

    def saved(self) -> list[tuple[str, tuple[Attempt, ...] | None]]:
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

    def _read(self, identifier: str, sha: str) -> tuple[Attempt, ...] | None:
        key = identifier, sha
        if key not in self.known:
            try:
                self.known[key] = Attempt.of(history.saved_result(self.store.root, identifier, sha))
            except (KeyError, OSError, TypeError, ValueError):
                return None
        return self.known[key]

    def _print(self, identifier: str, number: int) -> str | None:
        """The trades of a run, or of one of its groups; None if they cannot be read."""
        if identifier not in self.trades:
            try:
                with self.store.db() as db:
                    [sha] = db.execute(
                        "SELECT manifest_sha256 FROM hypothesis_runs WHERE id=?", (identifier,)
                    ).fetchone()
                value = history.saved_result(self.store.root, identifier, sha)
                self.trades[identifier] = prints(self.store.root, identifier, value)
            except (EOFError, KeyError, OSError, TypeError, ValueError, zlib.error):
                return None
        return self.trades[identifier][number]

    def twins(self) -> dict[tuple[str, ...], tuple[str, ...]]:
        """Every variant of a plan under the name of the first one with the same trades."""
        standing: dict[tuple[str, str, str], dict[Variant, dict[Period, Totals | None]]] = {}
        newest: dict[tuple[Variant, Period], tuple[str, int]] = {}
        for identifier, shown in self.saved():
            for number, one in enumerate(shown or ()):
                if one.planned:
                    idea = standing.setdefault((one.setup, one.symbol, one.direction), {})
                    idea.setdefault(one.variant, {})[one.period] = one.totals
                    newest[one.variant, one.period] = identifier, number

        def same(one: Variant, two: Variant, period: Period) -> bool:
            mine = self._print(*newest[one, period])
            return mine is not None and mine == self._print(*newest[two, period])

        names: dict[Variant, Variant] = {}
        for idea in standing.values():
            names |= twins(idea, same)
        return names

    def chosen(self, setup: str | None, symbol: str | None, told: Told | None) -> set[str]:
        """The runs that fit everything asked for; the setup and the pair of a damaged one are unknown."""
        return {
            identifier
            for identifier, shown in self.saved()
            if told in (None, _told(shown)) and _fits(shown, setup, symbol)
        }

    def groups(self, setup: str | None, symbol: str | None) -> dict[str, Any]:
        """What the history may be filtered by, and how many runs every result has under the filter."""
        shown = [found for _, found in self.saved()]
        readable = [found[0] for found in shown if found]
        setups, counts = {one.setup for one in readable}, {"r": 0, "other": 0, "damaged": 0}
        for found in shown:
            # Whose a damaged run is nobody knows, so no filter hides it.
            counts[_told(found)] += not found or _fits(found, setup, symbol)
        return {
            "setups": [key for key in SETUPS if key in setups] + sorted(setups - SETUPS.keys()),
            "symbols": sorted({one.symbol for one in readable}),
            "counts": counts,
        }

    def final_run(self, wanted: tuple[Attempt, ...]) -> str | None:
        """The final check that already showed everything a run asks for, maybe with more layers.

        A variant with the same trades on the history is the same one here.
        """
        finals = [
            (identifier, {attempt.variant for attempt in shown})
            for identifier, shown in self.saved()
            if shown and shown[0].final_of is not None
        ]
        variants = {attempt.variant for attempt in wanted}
        for identifier, seen in finals:
            if variants <= seen:
                return identifier
        names = self.twins() if finals else {}
        for identifier, seen in finals:
            if {names.get(v, v) for v in variants} <= {names.get(v, v) for v in seen}:
                return identifier
        return None

    def summary(self) -> dict[str, Any]:
        """How many variants and checks were tried, and what their intervals said.

        A run with layers of context shows several intervals, and every one is a check.
        A check is a variant on a period. Repeating it, on a newer revision or on ticks too,
        adds nothing: the newest readable result stands for it. Neither does another variant with
        the same trades. Final checks are counted apart.
        """
        names = self.twins()
        checks: dict[tuple[tuple[str, ...], tuple[str, ...]], Attempt] = {}
        finals: list[str] = []
        unreadable = 0
        for _, shown in self.saved():
            if shown is None:
                unreadable += 1
            elif shown[0].final_of is not None:
                finals.append(shown[0].setup)
            else:
                for one in shown:
                    checks[names.get(one.variant, one.variant), one.period] = one
        found = [attempt.setup for attempt in checks.values()] + finals

        def count(setup: str | None) -> dict[str, int]:
            kept = {key: a for key, a in checks.items() if setup in (None, a.setup)}
            rows = list(kept.values())
            return {
                "variants": len({variant for variant, _ in kept}),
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
        for run, shown in self.saved():
            if shown is None:
                request = self._request(run)
                rank += "final_of" in request and request.get("setup", DEFAULT) == setup
            else:
                rank += shown[0].final_of is not None and shown[0].setup == setup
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
