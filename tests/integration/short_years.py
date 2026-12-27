"""Calendar years cut to three trading weeks of February, in this process and in the worker."""

from datetime import datetime, timezone
from random import Random
import subprocess

from liqva import fx_m1, fx_study, hypothesis_run, hypothesis_trials, study_lifetime
from liqva.domain.v2 import TimeRange
from liqva.fx_calendar import zone_info
from liqva.hypothesis_run import HypothesisRequest
from liqva.services import hypothesis_jobs
from tests.unit.test_fx_m1 import MIN, us, write

SWEEP = "swing-sweep-reclaim-v1"
PINNED = ("series_id", "series_family", "revision_id", "manifest_sha256")
POPEN = subprocess.Popen
# The same cut for the worker, which starts from clean modules.
WORKER = """
import datetime
from liqva import hypothesis_run, hypothesis_trials
from liqva.domain.v2 import TimeRange
def us(*wall):
    return int(datetime.datetime(*wall, tzinfo=datetime.timezone.utc).timestamp()) * 1_000_000
hypothesis_run.year_range = lambda y: TimeRange(us(y, 2, 1), us(y, 2, 21, 22))
hypothesis_trials.FINAL = hypothesis_run.year_range(2026)
# HERE
from liqva.hypothesis_child import main
main()
"""


def short_year(year):
    return TimeRange(us(year, 2, 1), us(year, 2, 21, 22))


def cut(monkeypatch, worker=WORKER):
    for module in (hypothesis_run, hypothesis_trials, hypothesis_jobs):
        monkeypatch.setattr(module, "year_range", short_year)

    def popen(command, **options):
        place = command.index("-m")
        return POPEN([*command[:place], "-c", worker, *command[place + 2 :]], **options)

    monkeypatch.setattr(study_lifetime.subprocess, "Popen", popen)


def walk(profile, period, seed, skip=lambda minute: False):
    """A synthetic random walk over the trading minutes of the period, as one MT5 export."""
    rng, price, lines = Random(seed), 110_000, [fx_m1.HEADER]
    for session in fx_m1.sessions(profile, period):
        for minute in range(session.start_us, session.end_us, MIN):
            opening, price = price, price + rng.randint(-9, 9)
            high = max(opening, price) + rng.randrange(4)
            low = min(opening, price) - rng.randrange(4)
            if skip(minute):
                continue
            wall = datetime.fromtimestamp(minute // 1_000_000, timezone.utc).astimezone(
                zone_info(profile.zone)
            )
            prices = "\t".join(
                f"{v // 100_000}.{v % 100_000:05d}" for v in (opening, high, low, price)
            )
            lines.append(f"{wall:%Y.%m.%d\t%H:%M}:00\t{prices}\t9\t0\t0")
    return ("\r\n".join(lines) + "\r\n").encode()


def ingest(root, tmp_path, profile, periods, **options):
    for number, period in enumerate(periods):
        data = walk(profile, period, f"{profile.server}-{period.start_us}", **options)
        fx_m1.ingest(root, write(tmp_path, f"{profile.server}-{number}.csv", data), profile)


def pin(root, profile):
    [entry] = [e for e in fx_study.list_series(root) if e["series_id"] == profile.series_id]
    return {key: entry[key] for key in PINNED}


def body(root, profile, years, **changes):
    return {
        **pin(root, profile),
        "start_us": str(short_year(years[0]).start_us),
        "end_us": str(short_year(years[-1]).end_us),
        "years": list(years),
        "direction": "long",
        "zone_tf_s": 300,
        "setup": SWEEP,
        **changes,
    }


def request(root, profile, years, **changes):
    return HypothesisRequest.model_validate(body(root, profile, years, **changes))
