"""Two saved runs with a plan next to each other, from their verified evidence only.

Nothing is calculated anew and nothing is saved. The own numbers of each run are counted again
from its evidence: they must be exactly the saved ones, otherwise there is no comparison.
"""

from collections.abc import Callable, Iterable, Iterator
from contextlib import AbstractContextManager
from decimal import Decimal
import hashlib
import json
from pathlib import Path
from typing import Any

from liqva import hypothesis_history as history
from liqva.domain.hypothesis_comparison import candles_identity, years_identity
from liqva.domain.setups import DEFAULT, SETUPS
from liqva.domain.setups.long_life import BY_SOURCE
from liqva.domain.trade import ENDS
from liqva.domain.trade_statistics import PROFILES, InR, Random, Row, Side, TradeSample, place
from liqva.domain.trade_variants import Key, Variant, compare, shared_rules
from liqva.domain.v2 import TimeRange, digest
from liqva.hypothesis_run import year_range
from liqva.hypothesis_trades import CONFIRMED, described
from liqva.hypothesis_trials import Attempt
from liqva.ingest import contained_open
from liqva.services.hypothesis_jobs import HypothesisJobs
from liqva.storage import StorageError

MISMATCH = "hypothesis_variants_mismatch"
ADDED = ("evidence_sha256", "years_without_spread")  # Not a number of the trades themselves.
# When a candle of an entry began, and the key of the entry with its candidate.
Entry = tuple[int, Key, str]


def _require(fact: bool) -> None:
    if not fact:
        raise StorageError(MISMATCH)


# ---- which runs may be compared


def _span(period: tuple[str, ...]) -> tuple[str, ...]:
    """One whole year and a period with the same edges are the same."""
    if len(period) > 1:
        return period
    year = year_range(int(period[0]))
    return str(year.start_us), str(year.end_us)


def unfit(run: Attempt) -> str | None:
    """Why a run has no comparison at all."""
    if run.final_of is not None:
        return "final"
    return None if run.planned else "no_plan"


def refusal(one: Attempt, two: Attempt) -> str | None:
    """Why two runs cannot be compared, the simplest reason first."""
    for run in (one, two):
        if (reason := unfit(run)) is not None:
            return reason
    different = {
        "other_instrument": one.variant[0] != two.variant[0],
        "other_direction": one.direction != two.direction,
        "other_period": _span(one.period) != _span(two.period),
        "other_data": one.data != two.data,
        # Layers that only divide the entries follow the variant and change no trade.
        "same_variant": one.variant == two.variant,
    }
    return next((reason for reason, true in different.items() if true), None)


def _rows(jobs: HypothesisJobs, *identifiers: str) -> list[dict[str, Any]]:
    """The runs as the history shows them, oldest first; all of them without a choice."""
    with jobs.store.db() as db:
        rows = db.execute(
            "SELECT id,created_us,manifest_sha256 FROM hypothesis_runs ORDER BY created_us,id"
        ).fetchall()
    return [dict(row) for row in rows if not identifiers or row["id"] in identifiers]


def _shown(jobs: HypothesisJobs, row: dict[str, Any]) -> dict[str, Any]:
    told = history.overview(jobs.store.root, row["id"], row["manifest_sha256"])
    return {"id": row["id"], "created_us": str(row["created_us"]), **told}


def comparable(jobs: HypothesisJobs, identifier: str) -> dict[str, Any]:
    """The saved runs this one may be compared with: those of its setup first, the newest first."""
    mine = Attempt.of(jobs.read(identifier))[0]
    if (reason := unfit(mine)) is not None:
        return {"reason": reason, "runs": []}
    # A damaged run is absent here; the history shows it as damaged.
    known = {run: shown[0] for run, shown in jobs.attempts.saved() if shown}
    found = [
        row
        for row in reversed(_rows(jobs))
        if row["id"] in known and refusal(mine, known[row["id"]]) is None
    ]
    found.sort(key=lambda row: known[row["id"]].setup != mine.setup)
    return {"reason": None, "runs": [_shown(jobs, row) for row in found]}


# ---- the evidence of one run


def _entries(lines: Iterable[bytes], part: dict[str, Any], long: bool) -> Iterator[Entry]:
    """The entries of one journal, which is checked when it ends."""
    zones: dict[str, dict[str, str]] = {}
    checksum = hashlib.sha256()
    for raw in lines:
        checksum.update(raw)
        event = json.loads(raw)
        key = event["candidate"]
        if event.get("zone") is not None:
            zones[key] = event["zone"]
        if event["state"] not in CONFIRMED:
            continue
        stop = event.get("stop")
        if stop is None:  # A zone names the level by its far edge.
            stop = zones[key]["lower" if long else "upper"]
        yield int(event["event_time_us"]), (int(event["decision_us"]), Decimal(stop)), key
    _require(checksum.hexdigest() == part["events_sha256"])


def _side(told: dict[str, Any] | None) -> Side:
    if told is None:  # Without a spread there is no result after it.
        return Side("unknown", None, False)
    points = told["points"]
    return Side(told["end"], None if points is None else int(points), told["doubtful"])


def _row(line: dict[str, Any], bar_us: int, long: bool) -> Row:
    random = line["random"]
    return Row(
        bar_us,
        (int(line["price"]) - int(line["stop"])) * (1 if long else -1),
        int(line["nights"]),
        _side(line["gross"]),
        _side(line["net"]),
        None
        if random is None
        else Random(int(random["points"]), tuple(int(random["ends"][end]) for end in ENDS)),
    )


def _measure(told: dict[str, Any]) -> InR:
    return InR(
        told["pip_points"],
        told["interval_unit"] == "weeks",
        told["net"] is not None,
        tuple(told["no_trade"]),
        PROFILES[told["profile"]],
    )


def _check(sample: TradeSample, told: dict[str, Any], identity: str) -> InR:
    """The saved numbers are those of the evidence, every digit of them."""
    measure = _measure(told)
    saved = {key: value for key, value in told.items() if key not in ADDED}
    _require(described(sample, measure, identity) == saved)
    return measure


def _read(root: Path, identifier: str, value: dict[str, Any]) -> Variant:
    request, whole = value["request"], TradeSample()
    prefix, long = history.artifact_dir(identifier) + "/", request["direction"] == "long"
    instrument, tf = value["source"]["dataset"]["instrument_id"], request["observation_tf_s"]
    keys: list[Key] = []
    checksum = hashlib.sha256()

    def period(part: dict[str, Any], lines: Iterator[bytes], file: str) -> TradeSample:
        opened: Callable[[Path, str], AbstractContextManager[Iterable[bytes]]] = (
            contained_open if file == "events.jsonl" else history.year_events
        )
        sample = TradeSample()
        with opened(root, prefix + file) as events:
            for bar_us, key, candidate in _entries(events, part, long):
                raw = next(lines, b"null")
                checksum.update(raw)
                line = json.loads(raw)
                _require(line is not None)
                _require((line["candidate"], int(line["decision_us"])) == (candidate, key[0]))
                sample.entries += 1
                if line["reason"] is None:
                    sample.rows.append(_row(line, bar_us, long))
                    keys.append(key)
                else:
                    sample.no_trade[line["reason"]] += 1
        return sample

    def identity(part: dict[str, Any]) -> str:
        return candles_identity(
            instrument, tf, TimeRange(int(part["start_us"]), int(part["end_us"]))
        )

    years: dict[int, TradeSample] | None = None
    with history.year_events(root, prefix + history.TRADES_FILE) as raw_lines:
        lines = iter(raw_lines)
        if "years" in value:
            years = {}
            for part in value["years"]:
                sample = period(part, lines, history.year_file(part["year"]))
                _check(sample, part["trades"], identity(part))
                years[part["year"]] = sample
                whole.add(sample)
        else:
            whole = period(value, lines, "events.jsonl")
        _require(next(lines, None) is None)
    _require(checksum.hexdigest() == value["trades"]["evidence_sha256"])
    name = identity(request) if years is None else years_identity(instrument, tf, list(years))
    longest = value["spec"]["target_bars"] * tf
    return Variant(whole, keys, _check(whole, value["trades"], name), years, longest)


# ---- the comparison


def _lengths_by_source(mine: str, other: str) -> list[str]:
    """Numbers of another setup for steps that this one has too, but without a number: they say
    nothing about what differs, because the source of the level ends the step."""
    if mine not in SETUPS or other not in SETUPS:
        return []
    steps, theirs = SETUPS[mine].spec.phases, SETUPS[other].spec.phases
    return [theirs[step] for step, name in steps.items() if name == BY_SOURCE and step in theirs]


def changes(was: dict[str, Any], became: dict[str, Any]) -> list[dict[str, Any]]:
    """What differs between two results: the setup, timeframes, numbers, the plan and what else an
    entry needs. Null hours are the whole day, a null context is no required larger timeframe, null
    hours of a level are a level that does not come from hours.

    The numbers are the resolved ones: a usual value may depend on the timeframes. A number that
    only one of the setups or plans has is null in the other.
    """

    def told(value: dict[str, Any]) -> dict[tuple[str, str | None], Any]:
        request, spec = value["request"], value["spec"]
        return {
            ("setup", None): request.get("setup", DEFAULT),
            ("zone_tf_s", None): request["zone_tf_s"],
            ("observation_tf_s", None): request["observation_tf_s"],
            **{("parameter", name): spec[name] for name in request["parameters"]},
            ("plan", None): request["plan"]["id"],
            **{("plan_parameter", k): v for k, v in request["plan"]["parameters"].items()},
            ("hours", None): request.get("hours"),
            ("context", None): request["context"] if "context_required" in request else None,
            ("level_hours", None): request.get("level_hours"),
        }

    before, after = told(was), told(became)
    for mine, other in ((before, after), (after, before)):
        for name in _lengths_by_source(mine["setup", None], other["setup", None]):
            other.pop(("parameter", name), None)
    return [
        {"field": key[0], "name": key[1], "was": before.get(key), "became": after.get(key)}
        for key in dict.fromkeys([*before, *after])
        if before.get(key) != after.get(key)
    ]


def _identity(value: dict[str, Any], other: dict[str, Any]) -> str:
    """The seed of the intervals: the rules, the market and the period, which both runs share."""
    rules = shared_rules(*(PROFILES[run["trades"]["profile"]] for run in (value, other)))
    parts = value.get("years") or [value["request"]]
    edges = [part[edge] for part in parts for edge in ("start_us", "end_us")]
    instrument = value["source"]["dataset"]["instrument_id"]
    return digest("hypothesis-variants", [rules.profile, instrument, *edges])


def comparison(jobs: HypothesisJobs, one: str, two: str) -> dict[str, Any]:
    """The run saved earlier is what was, the later one is what it became, in whatever order."""
    values = {identifier: jobs.read(identifier) for identifier in (one, two)}
    known = {key: Attempt.of(value)[0] for key, value in values.items()}
    reason = refusal(known[one], known[two])
    if reason is not None:
        return {"reason": reason, "comparison": None}
    rows = _rows(jobs, one, two)
    was, became = (values[row["id"]] for row in rows)
    try:
        variants = [_read(jobs.store.root, row["id"], values[row["id"]]) for row in rows]
    except (ArithmeticError, EOFError, KeyError, OSError, TypeError, ValueError):
        raise StorageError("study_unavailable") from None
    after = became["trades"]["net"]
    counted = {row["setup"]: row["variants"] for row in jobs.attempts.summary()["setups"]}
    tried = dict.fromkeys(known[row["id"]].setup for row in rows)
    return {
        "reason": None,
        "comparison": {
            "was": {**_shown(jobs, rows[0]), "result": was["trades"]},
            "became": {**_shown(jobs, rows[1]), "result": became["trades"]},
            "changes": changes(was, became),
            **compare(variants[0], variants[1], _identity(was, became)),
            # Better is not yet profitable: the later run alone, by its own interval.
            "became_interval": None
            if after is None
            else place(after["mean_ci_low_r"], after["mean_ci_high_r"]),
            "tried": [{"setup": setup, "variants": counted[setup]} for setup in tried],
        },
    }
