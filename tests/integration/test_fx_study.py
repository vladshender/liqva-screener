"""Study on generated MT5 Bid bars via the secured API and real child."""

from datetime import datetime, timedelta
import json
from pathlib import Path
import subprocess
import sys

import pytest

from liqva import fx_m1, fx_study, fx_ticks, fx_ticks_csv, hypothesis_trials as trials
from liqva import study_artifact, study_history
from liqva.domain import Coverage
from liqva.domain.features import FX_STUDY_LAG_US
from liqva.domain.v2 import NATIVE_TIMEFRAMES, TimeRange
from liqva.storage import canonical
from liqva.study_history import MAX_SOURCE, STREAM_DIRECTORY
from liqva.study_job_contract import StreamedStudyRequest
from tests.integration.test_hypothesis_final import refuse_prices
from tests.integration.test_study_jobs import client_at, login
from tests.unit.test_fx_m1 import EURUSD, MIN, WEEK, at, csv, us, write

API = "/api/v2/research/streamed"


def payload(tmp_path, root, *, count=120, skip=(), ticks=50):
    revision = fx_m1.ingest(
        root, write(tmp_path, "synthetic.csv", csv(WEEK, count, skip, ticks=ticks)), EURUSD
    )
    return {
        "series_family": fx_m1.FAMILY,
        "series_id": EURUSD.series_id,
        "revision_id": revision["revision_id"],
        "manifest_sha256": revision["manifest_sha256"],
        "start_us": str(at(0)),
        "end_us": str(at(count)),
        "timeframe_s": "60",
        "horizons_us": [str(MIN), str(2 * MIN)],
        "max_delay_us": "0",
        "controls_us": [],
        "overlap": "allow",
        "left": "1",
        "right": "1",
        "side": "high",
        "path": {"upper_bps": "5", "lower_bps": "5"},
        "baseline": True,
    }


def start(client, service, headers, body, key):
    response = client.post(API + "/jobs", json=body, headers={**headers, "Idempotency-Key": key})
    assert response.status_code == 202, response.text
    assert service.thread is not None
    service.thread.join(20)
    assert not service.thread.is_alive() and not service.store.heavy.locked()
    job = service.detail_streamed(response.json()["data"]["job_id"])
    assert job["state"] == "succeeded", job
    return job["run_id"]


@pytest.mark.parametrize("fvg", [False, True], ids=["swing", "fvg"])
def test_fx_study_exact_http_outcomes_and_pinned_reproduction(tmp_path, monkeypatch, fvg):
    with client_at(tmp_path, monkeypatch, qualified=False) as (client, service):
        headers = login(client)
        assert client.get(API + "/fx-series").json()["data"] == {"series": []}
        body = payload(tmp_path, service.fx_root, skip={12})
        body["max_delay_us"] = str(MIN)
        if fvg:
            for key in ("left", "right", "side"):
                del body[key]
            body.update(rule="strict-three-candle-fvg-v1", direction="bearish")
        (listed,) = client.get(API + "/fx-series").json()["data"]["series"]
        assert listed["revision_id"] == body["revision_id"]
        assert listed["manifest_sha256"] == body["manifest_sha256"]
        assert listed["coverage"]["observed_minutes"] == "119"
        preflight = client.post(API + "/preflight", json=body, headers=headers).json()["data"]
        assert preflight["available"], preflight
        evidence = preflight["fx_evidence"]
        assert evidence["usable_bars"] == 119 and evidence["session_bars"] == 120
        assert evidence["profile"]["server_profile"]["zone"] == "Europe/Athens"
        assert evidence["gap_affected_detection_windows"] == 3
        body["quality_sha256"] = preflight["quality_sha256"]
        first = start(client, service, headers, body, "first")
        detail = client.get(f"{API}/history/{first}").json()["data"]
        (record,) = client.get(f"{API}/history").json()["data"]["runs"]
        assert record == detail["record"]
        assert record["summary"] == {
            "market": "fx",
            "symbol": "EURUSD",
            "instrument_market": "forex",
            "timeframe_s": "60",
            "series_family": "fx-m1-bid-v1",
            "rule": "bearish" if fvg else "high",
            "start_us": body["start_us"],
            "end_us": body["end_us"],
            "horizons_us": body["horizons_us"],
        }
        assert detail["fx_evidence"] == evidence
        assert detail["quality_scope"] == "fx-session-bar-coverage"
        rows = client.get(f"{API}/history/{first}/outcomes", params={"limit": 100}).json()["data"][
            "rows"
        ]
        event = next(row for row in rows if row["cohort"] == "event" and row["reason"] is None)
        assert event["path"]["mfe_ratio"] is not None
        assert int(event["start"]["available_at_us"]) >= int(event["available_at_us"])
        assert event["available_at_us"] == event["input_refs"][-1]["end_us"]
        assert evidence["release_policy"] == "fx-monotone-bar-release-v1"
        assert any(row["cohort"] == "baseline" and row["return_ratio"] is not None for row in rows)
        if not fvg:
            censored = [
                row
                for row in rows
                if row["cohort"] == "event" and row["event_time_us"] == str(at(10))
            ]
            assert len(censored) == 2
            assert all(
                row["reason"] == "excluded" and row["return_ratio"] is None for row in censored
            )
            assert (
                sum(cell["excluded"] for cell in detail["summaries"] if cell["cohort"] == "event")
                >= 2
            )
        first_root = service.store.root / STREAM_DIRECTORY / first
        source = (first_root / "source.json").read_bytes()
        assert len(source) <= MAX_SOURCE
        assert {
            "backend/liqva/fx_m1.py",
            "backend/liqva/fx_calendar.py",
            "backend/liqva/fx_study.py",
        } <= set(json.loads(source))
        extra = csv(WEEK + timedelta(minutes=120), 5, offset=100, ticks=50)
        new = fx_m1.ingest(service.fx_root, write(tmp_path, "append.csv", extra), EURUSD)
        assert new["revision_id"] != body["revision_id"]
        second = start(client, service, headers, body, "same-pinned-input")
        second_root = service.store.root / STREAM_DIRECTORY / second
        for name in study_artifact.MANIFEST, study_artifact.OUTCOMES:
            assert (second_root / "artifact" / name).read_bytes() == (
                first_root / "artifact" / name
            ).read_bytes()
        if not fvg:
            replay_from_source(tmp_path, service.fx_root, first_root)


def replay_from_source(tmp_path: Path, root: Path, run: Path):
    checkout = tmp_path / "retained"
    for name, text in json.loads((run / "source.json").read_bytes()).items():
        file = checkout / name
        file.parent.mkdir(parents=True, exist_ok=True)
        file.write_bytes(text.encode())
    replay = tmp_path / "replay"
    script = """
import json, sys
from itertools import batched
from pathlib import Path
sys.path.insert(0, sys.argv[1])
from liqva import fx_study, study_artifact
from liqva.domain.event_source import detector_for
from liqva.domain.features import BarRecord
from liqva.study_job_contract import NativeStreamJob
from liqva.study_worker import stage_bars
root, run, output = map(Path, sys.argv[2:])
manifest = json.loads((run / 'run.json').read_bytes())
execution = manifest['execution']
request = NativeStreamJob.parse(execution['request'])
prepared = fx_study.prepare(root, request.study, lambda: None)
assert prepared.quality_sha256 == request.study.quality_sha256
series = prepared.protocol.series
def records():
    return (BarRecord(series.bars, bar) for bar in prepared.bars)
staged = stage_bars(output.with_suffix('.jsonl'), (prepared.bars,), lambda: None)
assert staged.sha256 == execution['bars']['sha256']
study_artifact.write_artifact(output, batched(records(), 13),
    detector_for(series).results(records(), series, check=lambda: None), prepared.protocol)
"""
    result = subprocess.run(
        [
            sys.executable,
            "-I",
            "-B",
            "-c",
            script,
            str(checkout / "backend"),
            str(root),
            str(run),
            str(replay),
        ],
        cwd=checkout,
        capture_output=True,
        text=True,
        check=False,
        timeout=20,
    )
    assert result.returncode == 0, result.stderr
    for name in study_artifact.MANIFEST, study_artifact.OUTCOMES:
        assert (replay / name).read_bytes() == (run / "artifact" / name).read_bytes()


def test_fx_coverage_threshold_and_volume_refusal(tmp_path, monkeypatch):
    with client_at(tmp_path, monkeypatch, qualified=False) as (client, service):
        headers = login(client)
        body = payload(tmp_path, service.fx_root, count=100, skip=range(45, 55))
        accepted = client.post(API + "/preflight", json=body, headers=headers).json()["data"]
        assert accepted["available"] and accepted["fx_evidence"]["usable_bars"] == 90
        body["end_us"] = str(at(122))
        rejected = client.post(API + "/preflight", json=body, headers=headers).json()["data"]
        assert rejected["reason"] == "fx_study_insufficient_coverage"
        assert rejected["message"] == "Недостатньо повних даних за період (73% з потрібних 90%)"
        body["required_features"] = ["volume", "delta", "cvd"]
        response = client.post(API + "/preflight", json=body, headers=headers)
        assert response.json()["data"]["reason"] == fx_m1.NO_VOLUME
        response = client.post(
            API + "/jobs", json=body, headers={**headers, "Idempotency-Key": "volume"}
        )
        assert response.status_code == 409
        assert response.json()["error"]["code"] == fx_m1.NO_VOLUME
        assert service.thread is None


def series_of(tmp_path, root, wall, count, family):
    """Made-up minutes or ticks from a wall time of the server, as the body of a study of an hour."""
    if family == fx_m1.FAMILY:
        fx_m1.ingest(root, write(tmp_path, "made-up.csv", csv(wall, count, ticks=50)), EURUSD)
    else:
        lines = [fx_ticks_csv.HEADER]
        for i in range(count + 1):
            minute, bid = wall + timedelta(minutes=i), 12000 + i % 7
            stamp = f"{minute:%Y.%m.%d\t%H:%M:%S}.000"
            lines.append(f"{stamp}\t1.{bid:05}\t1.{bid + 3:05}\t\t\t6".encode())
        fx_ticks.ingest(root, write(tmp_path, "made-up.csv", b"\n".join(lines) + b"\n"), EURUSD)
    [entry] = fx_study.list_series(root)
    pinned = ("series_family", "series_id", "revision_id", "manifest_sha256")
    return {
        **{key: entry[key] for key in pinned},
        "timeframe_s": "60",
        "horizons_us": [str(MIN)],
        "max_delay_us": "0",
        "controls_us": [],
        "overlap": "allow",
        "left": "1",
        "right": "1",
        "side": "high",
    }


FAMILIES = pytest.mark.parametrize("family", [fx_m1.FAMILY, fx_ticks.FAMILY], ids=["m1", "ticks"])


@FAMILIES
def test_the_reserved_year_is_refused_before_any_price_is_read(tmp_path, monkeypatch, family):
    with client_at(tmp_path, monkeypatch, qualified=False) as (client, service):
        headers = login(client)
        # The data are there, and only the rule keeps them closed.
        body = series_of(tmp_path, service.fx_root, datetime(2026, 3, 2, 2), 120, family)
        inside = us(2026, 3, 2, 0), us(2026, 3, 2, 2)
        with monkeypatch.context() as patch:
            patch.setattr(trials, "RESERVED", TimeRange(us(2027, 1, 1), us(2028, 1, 1)))
            open_year = {**body, "start_us": str(inside[0]), "end_us": str(inside[1])}
            answer = client.post(API + "/preflight", json=open_year, headers=headers)
            assert answer.json()["data"]["available"], answer.text
        refuse_prices(monkeypatch)
        monkeypatch.setattr(fx_study, "prepare", lambda *_: pytest.fail("no price may be read"))
        edge = trials.RESERVED.start_us
        for number, (first, last) in enumerate(
            (
                inside,
                (edge - 60 * MIN, edge + MIN),
                (edge - 60 * MIN, edge + 60 * MIN),
                (us(2027, 1, 4), us(2027, 1, 4, 2)),
            )
        ):
            closed = {**body, "start_us": str(first), "end_us": str(last)}
            answer = client.post(API + "/preflight", json=closed, headers=headers).json()["data"]
            assert (answer["available"], answer["reason"]) == (False, "reserved_period")
            assert answer["message"] == (
                "2026 рік відкладено для фінальної перевірки. "
                "Виберіть кінець періоду не пізніше 31.12.2025."
            )
            keyed = {**headers, "Idempotency-Key": f"closed-{number}"}
            for proof in ({}, {"quality_sha256": "0" * 64}):
                refused = client.post(API + "/jobs", json={**closed, **proof}, headers=keyed)
                assert refused.status_code == 409, refused.text
                assert refused.json()["error"]["code"] == "reserved_period"
                assert refused.json()["error"]["message"] == answer["message"]
        assert service.thread is None and not service.store.heavy.locked()


@FAMILIES
def test_a_study_may_end_exactly_where_the_reserved_year_begins(tmp_path, monkeypatch, family):
    # The market closes two hours before the end of a real year, so the year here is made up:
    # it begins at one in the morning of an ordinary Monday.
    edge = us(2025, 1, 6, 1)
    monkeypatch.setattr(trials, "RESERVED", TimeRange(edge, us(2026, 1, 1)))
    with client_at(tmp_path, monkeypatch, qualified=False) as (client, service):
        headers = login(client)
        body = series_of(tmp_path, service.fx_root, WEEK + timedelta(hours=1), 180, family)
        body |= {"start_us": str(edge - 60 * MIN), "end_us": str(edge)}
        proof = client.post(API + "/preflight", json=body, headers=headers).json()["data"]
        assert proof["available"], proof
        body["quality_sha256"] = proof["quality_sha256"]
        run = start(client, service, headers, body, "edge")
        rows = client.get(f"{API}/history/{run}/outcomes", params={"limit": 100}).json()["data"]
        assert rows["rows"]
        assert all(ref["end_us"] <= str(edge) for row in rows["rows"] for ref in row["input_refs"])
        later = {**body, "end_us": str(edge + MIN)}
        answer = client.post(API + "/preflight", json=later, headers=headers).json()["data"]
        assert answer["reason"] == "reserved_period"


@pytest.mark.parametrize("width,tolerance", [(60, 0), (240, 1), (1440, 7)])
@pytest.mark.parametrize("pattern", ["limit", "over", "first", "last"])
def test_partial_fx_bar_tolerance(tmp_path, width, tolerance, pattern):
    # Tuesday at 17 NY starts a full FX day in January.
    base = datetime(2025, 1, 8)
    skip = {
        "limit": set(range(90 if width > 60 else 44, (90 if width > 60 else 44) + tolerance)),
        "over": set(range(90 if width > 60 else 44, (90 if width > 60 else 44) + tolerance + 1)),
        "first": {0, -11},
        "last": {width - 1},
    }[pattern]
    root = tmp_path / "fx"
    # Start before rollover so a missing edge crosses out of its quiet window.
    if pattern == "first":
        skip = set(range(-11, 1))
    if pattern == "last" and width == 1440:
        skip = set(range(width - 1, width + 31))
    data = csv(base - timedelta(minutes=15), width + 55, {i + 15 for i in skip}, ticks=50)
    rev = fx_m1.ingest(root, write(tmp_path, "fixture.csv", data), EURUSD)
    start_us = us(2025, 1, 7, 22)
    with fx_m1.reader(root) as reader:
        revision = reader.revision(EURUSD.series_id, rev["revision_id"])
        bounds = TimeRange(start_us, start_us + width * MIN)
        (exact,) = reader.completed(revision, bounds, width * 60)
        (study,) = reader.completed(revision, bounds, width * 60, study=True)
    if pattern == "limit":
        assert study.bar.coverage == Coverage.COMPLETE
        assert study.missing_minutes == tolerance
        if tolerance:
            assert exact.bar.coverage == Coverage.UNKNOWN
            assert study.bar.reasons == "fx_partial_observed_extrema"
            assert study.bar.high is not None and study.bar.low is not None
        return
    assert study.bar.coverage == Coverage.UNKNOWN and study.bar.open is None


def test_rollover_and_close_grid_are_causal_across_prefixes(tmp_path):
    rollover = 24 * 60
    bars = []
    for i, missing in enumerate(({rollover + 29}, {rollover + 29, rollover + 30})):
        root = tmp_path / str(i) / "fx"
        body = payload(tmp_path / str(i), root, count=rollover + 120, skip=missing)
        prepared = fx_study.prepare(root, StreamedStudyRequest.model_validate(body), lambda: None)
        with fx_m1.reader(root) as reader:
            revision = reader.revision(EURUSD.series_id, body["revision_id"])
            (raw,) = reader.completed(
                revision,
                TimeRange(at(rollover + 29), at(rollover + 30)),
                60,
                study=True,
            )
        assert raw.available_at_us >= at(rollover + 31)
        assert prepared.bars[rollover + 29].algorithm_available_at_us >= raw.available_at_us
        bars.append(prepared.bars)
    # As of 17:30 New York, identical prefixes expose neither candidate bar.
    prefix = [
        [bar for bar in version if bar.algorithm_available_at_us <= at(rollover + 30)]
        for version in bars
    ]
    assert prefix[0] and prefix[0] == prefix[1]
    for timeframe in (14_400, 86_400):
        bounds = TimeRange(us(2025, 3, 7, 22), us(2025, 3, 10, 21))
        for bucket in fx_m1.buckets(bounds, timeframe):
            assert fx_m1.close_at_or_after(bucket.start_us, timeframe) == bucket.start_us
            assert fx_m1.close_at_or_after(bucket.start_us + 1, timeframe) == bucket.end_us


def test_study_lag_covers_every_timeframe_with_long_and_short_missing_runs(tmp_path):
    count = 3 * 1440
    missing = {*range(300, 420), *range(1430, 1470), *range(2870, 2980), *range(4200, 4205)}
    root = tmp_path / "fx"
    body = payload(tmp_path, root, count=count, skip=missing)
    bounds = TimeRange(at(0), at(count))
    with fx_m1.reader(root) as reader:
        revision = reader.revision(EURUSD.series_id, body["revision_id"])
        delays = {}
        for timeframe in NATIVE_TIMEFRAMES:
            bars = reader.completed(revision, bounds, timeframe, study=True)
            assert bars
            delays[timeframe] = max(bar.available_at_us - bar.bar.end_us for bar in bars)
    assert delays[60] == 40 * MIN
    assert all(0 <= delay <= FX_STUDY_LAG_US for delay in delays.values())


@pytest.mark.parametrize("timeframe", [14_400, 86_400])
def test_fx_study_worker_publishes_on_new_york_grid_across_dst(tmp_path, monkeypatch, timeframe):
    with client_at(tmp_path, monkeypatch, qualified=False) as (client, service):
        headers = login(client)
        body = payload(tmp_path, service.fx_root, count=12)
        monday = datetime(2025, 3, 10)
        # EU is still on standard time. The broker opens an hour after New York.
        revision = fx_m1.ingest(
            service.fx_root,
            write(tmp_path, "spring.csv", csv(monday, 4 * 1440 - 60, ticks=50)),
            EURUSD,
        )
        body.update(
            revision_id=revision["revision_id"],
            manifest_sha256=revision["manifest_sha256"],
            start_us=str(us(2025, 3, 7, 22)),
            end_us=str(us(2025, 3, 13, 21)),
            timeframe_s=str(timeframe),
            horizons_us=[str(timeframe * 1_000_000)],
            max_delay_us=str(60 * MIN),
        )
        checked = client.post(API + "/preflight", json=body, headers=headers).json()["data"]
        assert checked["available"], checked
        body["quality_sha256"] = checked["quality_sha256"]
        run = start(client, service, headers, body, "dst")
        rows = client.get(f"{API}/history/{run}/outcomes", params={"limit": 100}).json()["data"][
            "rows"
        ]
        assert any(row["cohort"] == "baseline" and row["return_ratio"] is not None for row in rows)


def test_tick_study_api_prefers_separate_pinned_series_and_retains_replay(tmp_path, monkeypatch):
    with client_at(tmp_path, monkeypatch, qualified=False) as (client, service):
        headers = login(client)
        m1 = payload(tmp_path, service.fx_root, skip=set(range(15, 30)))
        rows = []
        for i in range(121):
            minute = WEEK + timedelta(minutes=i)
            bid = 12000 + i % 7
            rows.append(
                f"{minute:%Y.%m.%d\t%H:%M:%S}.000\t1.{bid:05}\t1.{bid + 3:05}\t\t\t6\n".encode()
            )
        ticks = write(tmp_path, "tick-synthetic.csv", fx_ticks_csv.HEADER + b"\n" + b"".join(rows))
        pin = fx_ticks.ingest(service.fx_root, ticks, EURUSD)
        listed, previous = client.get(API + "/fx-series").json()["data"]["series"]
        assert (
            listed["series_family"] == fx_ticks.FAMILY and previous["series_id"] == m1["series_id"]
        )
        assert listed["series_id"] != previous["series_id"]
        assert listed["coverage"]["observed_minutes"] == "120"
        assert listed["revision_id"] == fx_ticks.study_revision_id(
            pin["revision_id"].removeprefix(fx_ticks.REVISION_PREFIX)
        )
        body = {
            **m1,
            **{
                key: listed[key]
                for key in ("series_family", "series_id", "revision_id", "manifest_sha256")
            },
        }
        old_preflight = client.post(API + "/preflight", json=m1, headers=headers).json()["data"]
        assert old_preflight["reason"] == "fx_study_insufficient_coverage"
        preflight = client.post(API + "/preflight", json=body, headers=headers).json()["data"]
        assert preflight["available"], preflight
        assert preflight["fx_evidence"]["usable_bars"] == 120
        assert preflight["fx_evidence"]["family"] == fx_ticks.FAMILY
        bad = {**body, "revision_id": previous["revision_id"]}
        assert not client.post(API + "/preflight", json=bad, headers=headers).json()["data"][
            "available"
        ]

        body["quality_sha256"] = preflight["quality_sha256"]
        run_id = start(client, service, headers, body, "tick-derived")
        detail = client.get(f"{API}/history/{run_id}").json()["data"]
        (record,) = client.get(f"{API}/history").json()["data"]["runs"]
        assert record == detail["record"]
        assert record["summary"] == {
            "market": "fx",
            "symbol": "EURUSD",
            "instrument_market": "forex",
            "timeframe_s": "60",
            "series_family": "fx-ticks-bid-v1",
            "rule": "high",
            "start_us": body["start_us"],
            "end_us": body["end_us"],
            "horizons_us": body["horizons_us"],
        }
        assert detail["fx_evidence"] == preflight["fx_evidence"]
        run = service.store.root / STREAM_DIRECTORY / run_id
        assert "backend/liqva/fx_ticks.py" in json.loads((run / "source.json").read_bytes())
        replay_from_source(tmp_path, service.fx_root, run)


def test_history_summary_rejects_mismatched_job_request(tmp_path, monkeypatch):
    with client_at(tmp_path, monkeypatch, qualified=False) as (client, service):
        headers = login(client)
        body = payload(tmp_path, service.fx_root)
        proof = client.post(API + "/preflight", json=body, headers=headers).json()["data"]
        identifier = start(
            client, service, headers, body | {"quality_sha256": proof["quality_sha256"]}, "native"
        )
        with service.store.db() as db:
            (raw,) = db.execute(
                "SELECT body_json FROM study_jobs WHERE run_id=?", (identifier,)
            ).fetchone()
            job = json.loads(raw)
            job["study"]["side"] = "low"
            db.execute(
                "UPDATE study_jobs SET body_json=? WHERE run_id=?", (canonical(job), identifier)
            )

        response = client.get(f"{API}/history")
        assert response.status_code == 200, response.text
        (record,) = response.json()["data"]["runs"]
        assert record["id"] == identifier and record["mode"] == "native"
        assert record["summary"] is None
        response = client.get(f"{API}/history/{identifier}")
        assert response.status_code == 409
        assert response.json()["error"]["code"] == "study_unavailable"
        with pytest.raises(ValueError, match="^study_stream_job_run_mismatch$"):
            study_history.StudyHistory(service.store).show_streamed(identifier)


def test_history_summary_isolated_from_manifest_and_artifact_damage(tmp_path, monkeypatch):
    with client_at(tmp_path, monkeypatch, qualified=False) as (client, service):
        headers = login(client)
        body = payload(tmp_path, service.fx_root)
        proof = client.post(API + "/preflight", json=body, headers=headers).json()["data"]
        identifier = start(
            client, service, headers, body | {"quality_sha256": proof["quality_sha256"]}, "native"
        )
        history = study_history.StudyHistory(service.store)
        fixture = study_history.prepare_streamed_fixture(tmp_path / "fixture", size=80)
        unlinked = history.save_streamed_fixture(fixture)["id"]
        run = service.store.root / STREAM_DIRECTORY / identifier
        manifest = run / "run.json"
        original = manifest.read_bytes()

        def summaries():
            response = client.get(f"{API}/history")
            assert response.status_code == 200, response.text
            return {row["id"]: row["summary"] for row in response.json()["data"]["runs"]}

        def assert_unavailable():
            response = client.get(f"{API}/history/{identifier}")
            assert response.status_code == 409
            assert response.json()["error"]["code"] == "study_unavailable"

        original_summaries = summaries()
        assert original_summaries.keys() == {identifier, unlinked}
        assert original_summaries[identifier]["market"] == "fx"
        assert original_summaries[unlinked] is None
        # Listing requires neither source.json nor the outcomes file.
        source = run / "source.json"
        outcomes = run / "artifact" / study_artifact.OUTCOMES
        source_bytes, outcome_bytes = source.read_bytes(), outcomes.read_bytes()
        source.unlink()
        outcomes.unlink()
        assert summaries() == original_summaries
        assert_unavailable()
        source.write_bytes(source_bytes)
        outcomes.write_bytes(outcome_bytes)
        assert client.get(f"{API}/history/{identifier}").status_code == 200

        altered = json.loads(original)
        altered["created_us"] = "1"
        cap = study_history.STREAM_FILES["run.json"]
        for damaged in (canonical(altered).encode(), original[:-1], b" " * (cap + 1), None):
            if damaged is None:
                manifest.unlink()
            else:
                manifest.write_bytes(damaged)
            assert summaries() == {identifier: None, unlinked: None}
            assert_unavailable()

        # Even a manifest whose bytes match the ledger can lack a usable identity.
        dataset = altered["artifact"]["protocol"]["series"]["bars"]["dataset"]
        identity = json.loads(dataset.pop("identity_json"))
        for identity_json in (
            None,
            "[",
            canonical({"instrument": identity["instrument"] | {"market": "spot"}}),
        ):
            if identity_json is not None:
                dataset["identity_json"] = identity_json
            raw = canonical(altered).encode()
            manifest.write_bytes(raw)
            with service.store.db() as db:
                db.execute("DROP TRIGGER study_runs_no_update")
                db.execute(
                    "UPDATE study_runs SET manifest_sha256=? WHERE id=?",
                    (study_history.sha(raw), identifier),
                )
                db.execute(study_history.TRIGGERS["study_runs_no_update"])
            assert summaries() == {identifier: None, unlinked: None}
