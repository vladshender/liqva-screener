"""One setup on several calendar years. Every year is calculated as an ordinary run of its own."""

from dataclasses import asdict, replace
import gzip
from contextlib import ExitStack
from pathlib import Path
from typing import Any

from liqva import fx_study, hypothesis_trials as trials
from liqva.domain.hypothesis_comparison import Sample, describe, years_identity
from liqva.domain.hypothesis_types import HypothesisSummary
from liqva.domain.trade_statistics import TradeSample
from liqva.hypothesis_context import SHARE, Context, Journal
from liqva.hypothesis_life import Place, SetupCoverageError, Tally
from liqva.hypothesis_history import (
    TRADES_FILE,
    TRADES_LIMIT,
    YEAR_LIMIT,
    YEARS_FORMAT,
    year_file,
)
from liqva.hypothesis_run import (
    CHUNK,
    INTERPRETATION,
    TRADES_INTERPRETATION,
    STAGES,
    HypothesisRequest,
    Progress,
    add_counts,
    calculate,
    checked,
    compute,
    described,
    pinned,
    place_of,
    write_events,
)
from liqva.hypothesis_trades import described as told_trades
from liqva.study_worker import encoded

# Every step has a time limit of its own, so the number of years does not matter.
STEPS = ("checking", "computing", "combining")


class YearsCoverageError(fx_study.CoverageError):
    """Every year without enough whole bars, with the share it has."""

    def __init__(self, short: dict[int, int]) -> None:
        super().__init__(min(short.values()), 100)
        self.short = short

    @property
    def message(self) -> str:
        years = ", ".join(f"{year} ({share}%)" for year, share in self.short.items())
        return (
            f"Недостатньо повних даних: {years}. "
            f"Для кожного року потрібно щонайменше {fx_study.MIN_COVERAGE}%"
        )


def neighbours(req: HypothesisRequest, place: Place | None) -> set[int]:
    """Chosen years after which the market does not trade until the next chosen one begins."""
    if place is None or not req.years:
        return set()
    parts = [(year, req.of_year(year)) for year in req.years]
    return {
        year
        for (year, part), (_, following) in zip(parts, parts[1:])
        if not place.hours.between(int(part.end_us), int(following.start_us))
    }


def compute_years(
    root: Path, req: HypothesisRequest, directory: Path | None, *, chunk_us: int = CHUNK
) -> dict[str, Any]:
    """The years one by one; only what the total needs is kept from a finished year."""
    assert req.years
    total = len(req.years)

    def step(name: str, number: int) -> Progress:
        assert req.years
        place = f"{STEPS.index(name)}-{number:02d}-{total:02d}-{req.years[number - 1]}"

        def progress(stage: str, tf: int, end: int) -> None:
            if directory is not None:
                marker = f"progress-{place}-{STAGES[stage]}-{tf:05d}-{end:018d}"
                (directory / marker).touch(exist_ok=False)

        return progress

    years, rows, elapsed = [], [], []
    counts: HypothesisSummary | None = None
    tally, handed, carried_in = Tally(), 0, 0
    handed_over: frozenset[str] | None = None  # Who waited into this year from the last one.
    outside: frozenset[str] = frozenset()  # Who came from before the chosen years.
    entries, source_id = Sample(), ""
    trades, without_spread = TradeSample(), []
    place = place_of(root, req)
    measure, chosen = None, req.chosen
    if chosen is not None and place is not None:
        measure = chosen.measure(req.spec(), place.hours.profile)
    context = None
    if req.context is not None:
        required = chosen is not None and chosen.required
        context = Context.empty(req.context, measure or SHARE, required)
    joined = neighbours(req, place)
    with pinned(root, req) as (ref, read), ExitStack() as files:
        seen_file = trade_file = None
        if directory is not None and context is not None:
            seen_file = files.enter_context(Journal(directory))
        if directory is not None and measure is not None:
            trade_file = files.enter_context(Journal(directory, TRADES_FILE, TRADES_LIMIT))
        short, empty = {}, []
        for number, year in enumerate(req.years, 1):
            part, progress = req.of_year(year), step("checking", number)
            progress("reading", req.observation_tf_s, 0)
            try:
                grids = checked(
                    read, ref, part, chunk_us, lambda tf, at: progress("reading", tf, at)
                )
            except SetupCoverageError:
                empty.append(year)
            except fx_study.CoverageError as exc:
                short[year] = exc.percentage
            else:
                years.append({"year": year, "grids": grids})
        if short:
            raise YearsCoverageError(short)
        if empty:
            raise SetupCoverageError(req.zone_tf_s, 0, empty)
        if directory is None:
            return {"dataset": asdict(ref), "years": years}
        for number, year in enumerate(req.years, 1):
            part, progress = req.of_year(year), step("computing", number)
            progress("reading", req.observation_tf_s, 0)
            done = calculate(read, ref, part, chunk_us, progress, place)
            if done.owned is not None:
                # The case is counted where it ends, so both years must name the same ones.
                if handed_over is not None and handed_over != done.owned.carried:
                    raise ValueError("hypothesis_years_mismatch")
                carried = done.owned.carried
                outside = carried if handed_over is None else outside & carried
                handed_over = done.owned.waiting if year in joined else None
                handed += len(handed_over or ())
                carried_in += len(outside - (handed_over or frozenset()))
            progress("writing", req.observation_tf_s, int(part.end_us))
            path = directory / year_file(year)
            with (
                path.open("xb") as raw,
                # Neither a name nor a time: the same events are the same bytes.
                gzip.GzipFile("", "wb", 6, raw, mtime=0) as out,
            ):
                events_sha256 = write_events(done.result.events, out)
            if path.stat().st_size > YEAR_LIMIT:
                raise ValueError("hypothesis_artifact_limit")
            rows.append(
                {
                    "year": year,
                    "start_us": part.start_us,
                    "end_us": part.end_us,
                    "grids": done.grids,
                    **done.fields(events_sha256),
                }
            )
            part_counts, part_tally = done.total(year in joined)
            counts = part_counts if counts is None else add_counts(counts, part_counts)
            tally += part_tally
            elapsed += done.elapsed
            entries.add(done.sample)
            if context is not None and done.context is not None and seen_file is not None:
                context.add(done.context)
                seen_file.write(done.context.lines)
            if done.trades is not None and trade_file is not None:
                trades.add(done.trades.sample)
                trade_file.write(done.trades.lines)
                if not done.trades.measure.spread:
                    without_spread.append(year)
            source_id = done.result.source_id
            del done
    assert counts is not None
    words = INTERPRETATION if measure is None else TRADES_INTERPRETATION
    summary = {**described(counts, elapsed), "interpretation": words}
    if place is not None:
        summary |= replace(tally, carried_in=carried_in).fields()
    step("combining", total)("evaluating", req.observation_tf_s, int(req.end_us))
    identity = years_identity(ref.instrument_id, req.observation_tf_s, req.years)
    # Costs after the spread are known for all years or for none: a year is never left out.
    seen: dict[str, Any] = {}
    if measure is None:
        seen["comparison"] = describe(entries, identity)
    elif trade_file is not None:
        measure = replace(measure, spread=not without_spread)
        told = told_trades(trades, measure, identity)
        seen["trades"] = {**told, **trade_file.fields()}
        if without_spread:
            seen["trades"]["years_without_spread"] = without_spread
    if context is not None and seen_file is not None:
        if measure is not None:
            context.measure = measure
        context.check(entries if measure is None else trades)
        seen["context"] = {**context.fields(identity), **seen_file.fields()}
    detail = {
        "format": YEARS_FORMAT,
        "request": req.model_dump(),
        "spec": asdict(req.spec()),
        "spec_id": req.spec().spec_id,
        "source_id": source_id,
        "source": {"dataset": asdict(ref)},
        "summary": summary,
        **({} if place is None else {"handed_over": handed}),
        **seen,
        "event_count": sum(row["event_count"] for row in rows),
        "years": rows,
    }
    (directory / "result.json").write_bytes(encoded(detail))
    for marker in directory.glob("progress-*"):
        marker.unlink()
    return detail


def compute_any(root: Path, req: HypothesisRequest, directory: Path | None) -> dict[str, Any]:
    """Every way to calculate a run; the reserved year opens only for the final check."""
    if trials.reserved(int(req.end_us)) and not trials.is_final(req):
        raise ValueError("reserved_period")
    return (compute if req.years is None else compute_years)(root, req, directory)
