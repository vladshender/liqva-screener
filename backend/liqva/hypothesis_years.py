"""One setup on several calendar years. Every year is calculated as an ordinary run of its own."""

from dataclasses import asdict, replace
import gzip
from contextlib import nullcontext
from pathlib import Path
from typing import Any

from liqva import fx_study
from liqva.domain.hypothesis_comparison import Sample, describe, years_identity
from liqva.domain.hypothesis_types import HypothesisSummary
from liqva.hypothesis_context import Context, Journal
from liqva.hypothesis_life import Place, SetupCoverageError, Tally
from liqva.hypothesis_history import YEAR_LIMIT, YEARS_FORMAT, year_file
from liqva.hypothesis_run import (
    CHUNK,
    INTERPRETATION,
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
    context = None if req.context is None else Context.empty(req.context)
    place = place_of(root, req)
    joined = neighbours(req, place)
    evidence = nullcontext() if context is None or directory is None else Journal(directory)
    with pinned(root, req) as (ref, read), evidence as journal:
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
            if context is not None and done.context is not None and journal is not None:
                context.add(done.context)
                journal.write(done.context.lines)
            source_id = done.result.source_id
            del done
    assert counts is not None
    summary = {**described(counts, elapsed), "interpretation": INTERPRETATION}
    if place is not None:
        summary |= replace(tally, carried_in=carried_in).fields()
    step("combining", total)("evaluating", req.observation_tf_s, int(req.end_us))
    identity = years_identity(ref.instrument_id, req.observation_tf_s, req.years)
    seen: dict[str, Any] = {}
    if context is not None and journal is not None:
        context.check(entries)
        seen = {"context": {**context.fields(identity), **journal.fields()}}
    detail = {
        "format": YEARS_FORMAT,
        "request": req.model_dump(),
        "spec": asdict(req.spec()),
        "spec_id": req.spec().spec_id,
        "source_id": source_id,
        "source": {"dataset": asdict(ref)},
        "summary": summary,
        **({} if place is None else {"handed_over": handed}),
        "comparison": describe(entries, identity),
        **seen,
        "event_count": sum(row["event_count"] for row in rows),
        "years": rows,
    }
    (directory / "result.json").write_bytes(encoded(detail))
    for marker in directory.glob("progress-*"):
        marker.unlink()
    return detail


def compute_any(root: Path, req: HypothesisRequest, directory: Path | None) -> dict[str, Any]:
    return (compute if req.years is None else compute_years)(root, req, directory)
