"""One owned child, one heavy reservation, one immutable publication per successful job."""

from dataclasses import fields
import hashlib
import json
from pathlib import Path
import shutil
import sqlite3
import subprocess
from threading import Event, Lock, Thread
import time
from typing import Any
from uuid import uuid4

from liqva import fx_study, hypothesis_history as history
from liqva.crypto_ingest import safe_directory
from liqva import hypothesis_trials as trials
from liqva.domain.v2 import CALENDAR_TIMEFRAMES
from liqva.hypothesis_run import (
    STAGES,
    ActiveSeries,
    HypothesisRequest,
    compute,
    loaded_data,
    year_range,
)
from liqva.hypothesis_years import STEPS
from liqva.storage import Store, StorageError
from liqva.study_lifetime import ChildLifetime, reap_worker, spawn_worker
from liqva.study_worker import encoded
from liqva.services.study_jobs import CHILD_SECONDS, now


YEAR_PLACE = len("progress-0-01")
# A year of one-minute entries has five times the candles; a setup of a day, a week or a month
# reads years of history before its period.
LONG_SECONDS = 300.0


def step_seconds(req: HypothesisRequest) -> float:
    long = req.observation_tf_s == 60 or req.zone_tf_s in CALENDAR_TIMEFRAMES
    return LONG_SECONDS if long else CHILD_SECONDS


def _plan(req: HypothesisRequest) -> dict[str, Any] | None:
    return None if req.plan is None else req.plan.model_dump()


class FinalExists(StorageError):
    def __init__(self, run_id: str) -> None:
        super().__init__("final_exists")
        self.run_id = run_id


class YearsRefused(StorageError):
    def __init__(self, reason: str, years: list[int]) -> None:
        super().__init__(reason)
        self.years = years


class HypothesisJobs:
    def __init__(self, store: Store) -> None:
        self.store = store
        self.attempts = trials.Attempts(store)
        self.base = safe_directory(store.root / "hypotheses")
        self.gate = Lock()
        self.stop = Event()
        self.thread: Thread | None = None
        self.active: str | None = None
        self.closed = False
        with store.db() as db:
            db.execute(f"CREATE TABLE IF NOT EXISTS hypothesis_runs({history.RUN_DDL})")
            db.execute(f"CREATE TABLE IF NOT EXISTS hypothesis_jobs({history.JOB_DDL})")
            db.execute(
                "UPDATE hypothesis_jobs SET state='interrupted', error='process_interrupted', updated_us=? "
                "WHERE state IN ('running','cancel_requested')",
                (now(),),
            )
            orphans = db.execute("SELECT id FROM hypothesis_jobs WHERE run_id IS NULL").fetchall()
        for row in orphans:
            identifier = row[0]
            history.artifact_dir(identifier)
            for name in (identifier, ".stage-" + identifier):
                path = safe_directory(self.base / name)
                if path.exists():
                    shutil.rmtree(path)

    def detail(self, identifier: str) -> dict[str, Any]:
        with self.store.db() as db:
            row = db.execute("SELECT * FROM hypothesis_jobs WHERE id=?", (identifier,)).fetchone()
        if row is None:
            raise StorageError("not_found")
        progress = None
        if row["state"] == "running":
            history.artifact_dir(identifier)
            directory = safe_directory(self.base / (".stage-" + identifier))
            latest = max((p.name for p in directory.glob("progress-*")), default="")
            if latest:
                # A run on several years puts the place of the year before the stage.
                *place, rank, tf, end = latest.split("-")[1:]
                progress = {
                    "stage": next(name for name, value in STAGES.items() if value == int(rank)),
                    "timeframe_s": int(tf),
                    "through_us": str(int(end)),
                }
                if place:
                    step, number, total, year = map(int, place)
                    progress["year"] = {
                        "step": STEPS[step],
                        "number": number,
                        "total": total,
                        "year": year,
                    }
        return {
            "progress": progress,
            "job_id": row["id"],
            "state": row["state"],
            "stage": progress["stage"] if progress else row["state"],
            "run_id": row["run_id"],
            "created_us": str(row["created_us"]),
            "updated_us": str(row["updated_us"]),
            "error_code": row["error"],
            "message": row["message"],
        }

    def admit(self, req: HypothesisRequest) -> None:
        """Keep the reserved year closed to everything but the final check of a saved variant.

        Runs before any price is read and before anything is created.
        """
        if req.final_of is None:
            if req.years is not None:
                return self._admit_years(req, req.years)
            if int(req.end_us) > trials.RESERVED.start_us:
                raise StorageError("reserved_period")
            return
        if (int(req.start_us), int(req.end_us)) != (trials.FINAL.start_us, trials.FINAL.end_us):
            raise StorageError("reserved_period")
        try:
            value = self.read(req.final_of)
            origin = HypothesisRequest.model_validate(value["request"])
        except (StorageError, ValueError):
            raise StorageError("final_origin_unavailable") from None
        if origin.final_of is not None:
            raise StorageError("final_origin_unavailable")
        if (req.series_family, req.series_id, req.spec(), req.context, _plan(req)) != (
            origin.series_family,
            origin.series_id,
            origin.spec(),
            origin.context,
            _plan(origin),
        ):
            raise StorageError("final_mismatch")
        shown = trials.Attempt.of(value)
        existing = self.attempts.final_run(shown)
        if existing is not None:
            raise FinalExists(existing)
        if shown[0].interval == "no_interval":
            raise StorageError("final_no_interval")
        root = self.store.root / "fx-m1"
        try:
            profile, order, loaded = loaded_data(root, req)
            _, first, _ = loaded_data(root, origin)
        except (ValueError, OSError, sqlite3.Error) as exc:
            raise StorageError("study_unavailable") from exc
        if order < first:
            raise StorageError("final_mismatch")
        if not trials.covers(profile, loaded, trials.FINAL):
            raise StorageError("final_data_incomplete")

    def years(self) -> dict[str, Any]:
        """The calendar years of every series, whole or in part; no price is read."""
        root = self.store.root / "fx-m1"
        series = []
        try:
            for entry in fx_study.list_series(root):
                pin = ActiveSeries(*(entry[f.name] for f in fields(ActiveSeries)))
                profile, _, loaded = loaded_data(root, pin)
                rows = [
                    {
                        "year": year,
                        "whole": whole,
                        "reserved": year_range(year).end_us > trials.RESERVED.start_us,
                    }
                    for year, whole in trials.loaded_years(profile, loaded).items()
                ]
                names = {"series_id": pin.series_id, "revision_id": pin.revision_id}
                series.append({**names, "years": rows})
        except (ValueError, OSError, sqlite3.Error) as exc:
            raise StorageError("study_unavailable") from exc
        return {"series": series}

    def _admit_years(self, req: HypothesisRequest, years: list[int]) -> None:
        """Whether each year may be used and has any data; the worker checks how much of it."""
        late = [year for year in years if year_range(year).end_us > trials.RESERVED.start_us]
        if late:
            raise YearsRefused("reserved_period", late)
        try:
            profile, _, loaded = loaded_data(self.store.root / "fx-m1", req)
        except (ValueError, OSError, sqlite3.Error) as exc:
            raise StorageError("study_unavailable") from exc
        known = trials.loaded_years(profile, loaded)
        missing = [year for year in years if year not in known]
        if missing:
            raise YearsRefused("years_not_loaded", missing)

    def final_check(self, identifier: str) -> dict[str, Any]:
        """Whether a saved run can go to the reserved year now, and the request that does it."""
        # The check has its own period, however many years the saved run had.
        saved = {k: v for k, v in self.read(identifier)["request"].items() if k != "years"}
        answer: dict[str, Any] = {
            "holdout": trials.HOLDOUT,
            "reason": None,
            "run_id": None,
            "request": None,
        }
        try:
            active = next(
                (
                    entry
                    for entry in fx_study.list_series(self.store.root / "fx-m1")
                    if entry["series_id"] == saved["series_id"]
                ),
                saved,
            )
        except (ValueError, OSError, sqlite3.Error) as exc:
            raise StorageError("study_unavailable") from exc
        try:
            req = HypothesisRequest.model_validate(
                {
                    **saved,
                    "revision_id": active["revision_id"],
                    "manifest_sha256": active["manifest_sha256"],
                    "start_us": str(trials.FINAL.start_us),
                    "end_us": str(trials.FINAL.end_us),
                    "final_of": identifier,
                }
            )
        except ValueError:  # A setup or a limit this version no longer has.
            return {**answer, "reason": "final_origin_unavailable"}
        try:
            self.admit(req)
        except FinalExists as exc:
            return {**answer, "reason": str(exc), "run_id": exc.run_id}
        except StorageError as exc:
            return {**answer, "reason": str(exc)}
        return {**answer, "request": req.model_dump()}

    def start(self, key: str, req: HypothesisRequest) -> dict[str, Any]:
        body = encoded(req.model_dump())
        sha = hashlib.sha256(body).hexdigest()
        with self.gate:
            with self.store.db() as db:
                existing = db.execute(
                    "SELECT id,body_hash FROM hypothesis_jobs WHERE request_key=?", (key,)
                ).fetchone()
                if existing:
                    if existing["body_hash"] != sha:
                        raise StorageError("idempotency_conflict")
                    return self.detail(existing["id"])
                if db.execute("SELECT count(*) FROM hypothesis_jobs").fetchone()[0] >= 1000:
                    raise StorageError("study_job_limit")
            self.admit(req)
            if self.closed or not self.store.heavy.acquire(blocking=False):
                raise StorageError("job_busy")
            identifier = str(uuid4())
            try:
                self.store.admit(sum(history.files_of(req.years, req.model_dump().keys()).values()))
                # Reading many years takes minutes, so there the worker does it before the rest.
                if req.years is None:
                    try:
                        compute(self.store.root / "fx-m1", req, None)
                    except fx_study.CoverageError:
                        raise
                    except (ValueError, OSError) as exc:
                        raise StorageError("study_unavailable") from exc
                with self.store.db() as db:
                    stamp = now()
                    db.execute(
                        "INSERT INTO hypothesis_jobs VALUES(?,?,?,'running',?,?,NULL,NULL,NULL)",
                        (identifier, key, sha, stamp, stamp),
                    )
                self.stop.clear()
                self.active = identifier
                self.thread = Thread(
                    target=self._run,
                    args=(identifier, body, step_seconds(req)),
                    name="fx-hypothesis",
                )
                self.thread.start()
            except BaseException:
                self.active = None
                self.thread = None
                try:
                    self._failed(identifier, "failed", "study_unavailable", None)
                finally:
                    self.store.heavy.release()
                raise
            return self.detail(identifier)

    def _failed(self, identifier: str, state: str, error: str, message: str | None) -> None:
        with self.store.db() as db:
            db.execute(
                "UPDATE hypothesis_jobs SET state=?,error=?,message=?,updated_us=? WHERE id=? AND run_id IS NULL",
                (state, error, message, now(), identifier),
            )

    def _child(self, directory: Path, seconds: float = CHILD_SECONDS) -> None:
        """One period has one time limit; with several years every step on a year has its own."""
        deadline = time.monotonic() + seconds
        place = ""
        lifetime = ChildLifetime(self.store.root)
        try:
            child = spawn_worker(lifetime, directory, hypothesis=True)
            try:
                while not self.stop.is_set():
                    if time.monotonic() >= deadline:
                        raise ValueError("study_timeout")
                    try:
                        if child.wait(timeout=0.1) != 0:
                            raise ValueError("study_unavailable")
                        return
                    except subprocess.TimeoutExpired:
                        latest = max(
                            (p.name for p in directory.glob("progress-?-??-??-*")), default=""
                        )
                        if latest[:YEAR_PLACE] != place:
                            place = latest[:YEAR_PLACE]
                            deadline = time.monotonic() + seconds
                raise ValueError("cancelled")
            finally:
                reap_worker(child)
        finally:
            lifetime.close()

    def _run(self, identifier: str, body: bytes, seconds: float) -> None:
        directory = self.base / (".stage-" + identifier)
        try:
            safe_directory(directory).mkdir(parents=True)
            history.put(directory / "request.json", body)
            source = history.source_bytes()
            history.put(directory / "source.json", source)
            self._child(directory, seconds)
            if source != history.source_bytes():
                raise ValueError("study_source_changed")
            with self.gate:
                if self.stop.is_set():
                    raise ValueError("cancelled")
                sha = history.publish(directory, identifier)
                with self.store.db() as db:
                    stamp = now()
                    db.execute(
                        "INSERT INTO hypothesis_runs VALUES(?,?,?)", (identifier, sha, stamp)
                    )
                    db.execute(
                        "UPDATE hypothesis_jobs SET state='succeeded',updated_us=?,run_id=? WHERE id=?",
                        (stamp, identifier, identifier),
                    )
        except Exception as exc:
            error = (
                "cancelled"
                if self.stop.is_set()
                else ("study_timeout" if str(exc) == "study_timeout" else "study_unavailable")
            )
            message = None
            if error == "study_unavailable" and (directory / "error.json").is_file():
                detail = json.loads((directory / "error.json").read_bytes())
                error, message = detail["reason"], detail["message"]
            self._failed(
                identifier, "cancelled" if error == "cancelled" else "failed", error, message
            )
        finally:
            try:
                if directory.exists():
                    shutil.rmtree(safe_directory(directory))
            finally:
                with self.gate:
                    self.active = None
                    self.store.heavy.release()

    def cancel(self, identifier: str) -> dict[str, Any]:
        with self.gate:
            if self.active == identifier:
                with self.store.db() as db:
                    db.execute(
                        "UPDATE hypothesis_jobs SET state='cancel_requested',updated_us=? "
                        "WHERE id=? AND state='running'",
                        (now(), identifier),
                    )
                self.stop.set()
            return self.detail(identifier)

    def close(self) -> None:
        with self.gate:
            self.closed = True
            self.stop.set()
            thread = self.thread
        if thread:
            thread.join()

    def read(self, identifier: str) -> dict[str, Any]:
        with self.store.db() as db:
            row = db.execute(
                "SELECT manifest_sha256 FROM hypothesis_runs WHERE id=?", (identifier,)
            ).fetchone()
        if row is None:
            raise StorageError("not_found")
        return history.verified_result(self.store.root, identifier, row[0])
