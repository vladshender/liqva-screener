"""One setup on several calendar years. Every year is calculated as an ordinary run of its own."""

from dataclasses import asdict
import gzip
from pathlib import Path
from typing import Any

from liqva import fx_study
from liqva.domain.hypothesis_comparison import Sample, describe, years_identity
from liqva.domain.hypothesis_types import HypothesisSummary
from liqva.hypothesis_history import YEAR_LIMIT, YEARS_FORMAT, year_file
from liqva.hypothesis_run import (
    CHUNK,
    INTERPRETATION,
    STAGES,
    HypothesisRequest,
    Progress,
    add_counts,
    calculate,
    compute,
    described,
    pinned,
    prepare,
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
    entries, source_id = Sample(), ""
    with pinned(root, req) as (ref, read):
        short = {}
        for number, year in enumerate(req.years, 1):
            part, progress = req.of_year(year), step("checking", number)
            progress("reading", req.observation_tf_s, 0)
            try:
                grids = [
                    prepare(read, ref, part, tf, chunk_us, lambda at: progress("reading", tf, at))[
                        2
                    ]
                    for tf in req.grids
                ]
            except fx_study.CoverageError as exc:
                short[year] = exc.percentage
            else:
                years.append({"year": year, "grids": grids})
        if short:
            raise YearsCoverageError(short)
        if directory is None:
            return {"dataset": asdict(ref), "years": years}
        for number, year in enumerate(req.years, 1):
            part, progress = req.of_year(year), step("computing", number)
            progress("reading", req.observation_tf_s, 0)
            done = calculate(read, ref, part, chunk_us, progress)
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
            counts = done.counts if counts is None else add_counts(counts, done.counts)
            elapsed += done.elapsed
            entries.add(done.sample)
            source_id = done.result.source_id
            del done
    assert counts is not None
    step("combining", total)("evaluating", req.observation_tf_s, int(req.end_us))
    detail = {
        "format": YEARS_FORMAT,
        "request": req.model_dump(),
        "spec": asdict(req.spec()),
        "spec_id": req.spec().spec_id,
        "source_id": source_id,
        "source": {"dataset": asdict(ref)},
        "summary": {**described(counts, elapsed), "interpretation": INTERPRETATION},
        "comparison": describe(
            entries, years_identity(ref.instrument_id, req.observation_tf_s, req.years)
        ),
        "event_count": sum(row["event_count"] for row in rows),
        "years": rows,
    }
    (directory / "result.json").write_bytes(encoded(detail))
    for marker in directory.glob("progress-*"):
        marker.unlink()
    return detail


def compute_any(root: Path, req: HypothesisRequest, directory: Path | None) -> dict[str, Any]:
    return (compute if req.years is None else compute_years)(root, req, directory)
