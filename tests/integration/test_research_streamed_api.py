"""Offline native/HTTP boundary tests using an isolated trust anchor and real worker."""

from dataclasses import replace
from fractions import Fraction
import hashlib
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
from threading import Event
from types import SimpleNamespace
from uuid import UUID

from fastapi.testclient import TestClient
from pytest import MonkeyPatch, raises

from liqva import backup, hypothesis_trials as trials, source_evidence, study_artifact
from liqva import study_history
from liqva.api import ORIGIN, create_app
from liqva.storage import canonical
from liqva.study_history import StudyHistory, example_provenance, prepare_streamed_fixture
from liqva.study_job_contract import MAX_NATIVE_BARS
from scripts.event_study_example import example_result
from tests.integration.test_api import TOKEN
from tests.integration.test_crypto_ingest import row
from tests.integration.test_source_evidence import client, fixture
from tests.integration.test_study_jobs import MINUTE, START

BASE = "/api/v2/research/streamed"
LEGACY = "/api/v2/research"


def test_native_streamed_http_in_isolated_checkout(tmp_path):
    isolated_native_checkout(tmp_path, "swing")


def test_fvg_native_streamed_http_in_isolated_checkout(tmp_path):
    isolated_native_checkout(tmp_path, "fvg")


def test_baseline_native_http_and_restore_in_isolated_checkout(tmp_path):
    isolated_native_checkout(tmp_path, "baseline")


def test_crypto_of_2026_stays_open_in_isolated_checkout(tmp_path):
    isolated_native_checkout(tmp_path, "crypto-2026")


def isolated_native_checkout(tmp_path, rule):
    # Both processes must read the same proof card and source bundle. Give this
    # test its own package tree rather than altering the actual shipped trust anchor.
    root = Path(__file__).resolve().parents[2]
    checkout = tmp_path / "src"
    shutil.copytree(
        root / "backend", checkout / "backend", ignore=shutil.ignore_patterns("__pycache__")
    )
    for name in ("requirements.lock", "pyproject.toml"):
        shutil.copyfile(root / name, checkout / name)
    (checkout / "scripts").mkdir()
    shutil.copyfile(
        root / "scripts/event_study_example.py", checkout / "scripts/event_study_example.py"
    )
    env = {**os.environ, "PYTHONPATH": os.pathsep.join(map(str, (checkout / "backend", root)))}
    result = subprocess.run(
        [sys.executable, "-B", "-P", __file__, str(tmp_path), rule],
        cwd=checkout,
        env=env,
        capture_output=True,
        text=True,
        timeout=90,
    )
    assert result.returncode == 0, result.stdout + result.stderr


def read(http, url, **kwargs):
    response = http.get(url, **kwargs)
    assert response.status_code == 200, response.text
    return response.json()["data"]


def test_statistics_read_full_saved_artifact_once_and_fail_closed(tmp_path, monkeypatch):
    def exact(value):
        units = round(value * 10**12)
        whole, fraction = divmod(abs(units), 10**12)
        return f"{'-' if units < 0 else ''}{whole}.{fraction:012d}"

    owner = tmp_path / "owner"
    with client(owner, None) as (http, jobs, _):
        fixture = prepare_streamed_fixture(tmp_path / "fixture", size=260)
        history = StudyHistory(jobs.store)
        run = history.save_streamed_fixture(fixture)
        legacy = history.save(example_result(), example_provenance())
        path = BASE + "/history/" + run["id"]
        detail = read(http, path)
        page = read(http, path + "/outcomes")
        artifact = owner / "research-v2" / run["id"] / "artifact"
        content = artifact / "outcomes.jsonl"
        original = content.read_bytes()
        rows = [json.loads(line) for line in original.splitlines()]
        assert len(rows) > len(page["rows"]) == 100

        scans = []
        scan = study_artifact._scan_rows

        def counted(*args, **kwargs):
            scans.append(args[2])
            return scan(*args, **kwargs)

        monkeypatch.setattr(study_artifact, "_scan_rows", counted)
        statistics = read(http, path + "/statistics")
        assert scans == [len(rows)]
        assert statistics["record"] == detail["record"]
        assert statistics["outcome_count"] == len(rows)
        assert statistics["profile"] == "streamed-study-descriptive-v1"
        assert statistics["statistics_profile"] == "cluster-bootstrap-2000-p2.5-p97.5-min30-v1"
        assert statistics["trial_status"] == "exploratory"
        assert all(
            statistics[key] is None
            for key in ("trials_in_snapshot", "trial_rank", "trials_on_revision")
        )
        assert statistics["comparisons"] == []
        assert len(statistics["cells"]) == len(detail["summaries"])
        assert statistics["record"]["artifact_content_sha256"] == (
            "59647e482a93ae316e67cb616ef566fb56e635cd275f7c6d265c3d91e9162dd0"
        )
        assert [
            (cell["independent_clusters"], cell["mean_ci_low"], cell["mean_ci_high"])
            for cell in statistics["cells"]
        ] == [
            (128, "0.200000000000", "0.200000000000"),
            (128, "0.000000000000", "0.000000000000"),
            (1, None, None),
            (0, None, None),
            (0, None, None),
            (0, None, None),
        ]
        for cell, summary in zip(statistics["cells"], detail["summaries"], strict=True):
            assert all(
                cell[key] == summary[key]
                for key in (
                    "cohort",
                    "horizon_us",
                    "anchors",
                    "eligible",
                    "censored",
                    "excluded",
                    "overlap_rejected",
                    "mean_return",
                )
            )
            sample = [
                row
                for row in rows
                if (row["cohort"], row["horizon_us"]) == (cell["cohort"], cell["horizon_us"])
            ]
            values = sorted(
                Fraction(row["return_ratio"]) for row in sample if row["reason"] is None
            )
            count = len(values)
            assert (cell["anchors"], cell["eligible"], cell["censored"]) == (
                len(sample),
                count,
                len(sample) - count,
            )
            for sign, direction in (("positive", 1), ("negative", -1), ("zero", 0)):
                matched = sum(((value > 0) - (value < 0)) == direction for value in values)
                assert cell[sign] == {
                    "count": matched,
                    "share": exact(Fraction(matched, count)) if count else None,
                }
            assert cell["mean_return"] == (exact(sum(values) / count) if count else None)
            for field, p in (("minimum", 0), ("p25", 1), ("median", 2), ("p75", 3), ("maximum", 4)):
                expected = None
                if count:
                    index, weight = divmod((count - 1) * p, 4)
                    expected = exact(
                        (values[index] * (4 - weight) + values[min(index + 1, count - 1)] * weight)
                        / 4
                    )
                assert cell[field + "_return"] == expected

        assert content.read_bytes() == original
        assert read(http, path + "/outcomes") == page
        assert http.get(path + "/statistics?limit=1").status_code == 422
        assert http.get(BASE + "/history/invalid/statistics").status_code == 422
        assert http.get(BASE + "/history/" + legacy["id"] + "/statistics").status_code == 404
        last = original.rfind(b'"return_ratio":')
        assert last > sum(len(canonical(row).encode()) + 1 for row in page["rows"])
        content.write_bytes(
            original[:last] + original[last:].replace(b'"return_ratio":', b'"invalid_name":', 1)
        )
        response = http.get(path + "/statistics")
        assert "study_unavailable" in response.text and "data" not in response.json()
        content.write_bytes(original)
        (artifact / "complete").unlink()
        assert "study_unavailable" in http.get(path + "/statistics").text

    # The same saved run still requires the normal loopback session.
    with TestClient(create_app(owner, [], TOKEN), base_url=ORIGIN) as http:
        assert http.get(path + "/statistics").status_code == 401


def finish(jobs, http, identifier, state):
    jobs.thread.join(30)
    assert not jobs.thread.is_alive() and not jobs.store.heavy.locked()
    assert jobs.child.poll() is not None
    job = read(http, BASE + "/jobs/" + identifier)
    assert job["state"] == state and job["mode"] == "native", job
    return job


def scenario(tmp, patch):
    owner, market, request, card, _, _ = fixture(
        tmp,
        patch,
        rows=[
            row(event_id=str(i), price=str(100 + i % 2), qty="1", offset=i * 60_000 + 1)
            for i in range(120)
        ],
    )
    request["end_us"] = str(START + 120 * MINUTE)
    card["span"]["end_us"] = request["end_us"]
    path = Path(source_evidence.__file__).with_name("source-qualification-v1.json")
    resolver = path.with_name("source_evidence.py")

    def card_bytes():
        return canonical(card).encode()

    def anchor(previous):
        raw = card_bytes()
        current = hashlib.sha256(raw).hexdigest()
        shipped = resolver.read_text()
        resolver.write_text(shipped.replace(previous, current))
        path.write_bytes(raw)
        patch.setattr(source_evidence, "_CARD", path)
        patch.setattr(source_evidence, "_CARD_SHA256", current)

    original_anchor = hashlib.sha256(path.read_bytes()).hexdigest()
    patch.setattr(source_evidence, "_CARD", path)
    with client(owner, market) as (http, jobs, headers):
        legacy_row = StudyHistory(jobs.store).save(example_result(), example_provenance())
        staged = prepare_streamed_fixture(tmp / "fixture", size=16)
        synthetic = StudyHistory(jobs.store).save_streamed_fixture(staged)
        preflight = BASE + "/preflight"
        post_job = BASE + "/jobs"
        locked = {**headers, "Idempotency-Key": "native"}
        assert not http.post(preflight, json=request, headers=headers).json()["data"]["available"]
        assert (
            http.post(preflight, json=request, headers={"Origin": headers["Origin"]}).status_code
            == 403
        )
        assert http.post(post_job, json={"size": 16, "batch": 8}, headers=locked).status_code == 422
        oversized = request | {"end_us": str(START + (MAX_NATIVE_BARS + 1) * MINUTE)}
        assert http.post(preflight, json=oversized, headers=headers).status_code == 422
        anchor(original_anchor)
        assert (
            http.post(preflight, json=request, headers=headers).json()["data"]["reason"]
            == "native_provider_source_required"
        )

        # Only this disposable copy simulates an accepted provider proof with generated rows.
        card["witness"] = "provider-source"
        anchor(source_evidence._CARD_SHA256)
        proof = http.post(preflight, json=request, headers=headers).json()["data"]
        assert proof["available"], proof
        bad = request | {"manifest_sha256": "0" * 64}
        assert http.post(preflight, json=bad, headers=headers).status_code == 409
        stale = request | {"quality_sha256": "0" * 64}
        assert not http.post(preflight, json=stale, headers=headers).json()["data"]["available"]
        assert http.post(post_job, json=stale, headers=locked).status_code == 409
        assert http.post(post_job, json=request, headers=locked).status_code == 409
        request["quality_sha256"] = proof["quality_sha256"]
        with MonkeyPatch.context() as limits:
            limits.setattr(jobs.store, "limits", replace(jobs.store.limits, spill_bytes=1))
            response = http.post(post_job, json=request, headers=locked)
            assert response.status_code == 409 and "disk_capacity" in response.text

        ready, resume = Event(), Event()

        def at_worker(point):
            if point == "child_started":
                ready.set()
                assert resume.wait(10)

        jobs.hook = at_worker
        cancel_headers = {**headers, "Idempotency-Key": "cancel"}
        response = http.post(post_job, json=request, headers=cancel_headers)
        assert response.status_code == 202, response.text
        identifier = response.json()["data"]["job_id"]
        try:
            assert ready.wait(20)
            assert http.post(preflight, json=request, headers=headers).status_code == 409
            stopped = http.post(post_job + "/" + identifier + "/cancel", json={}, headers=headers)
            assert stopped.json()["data"]["state"] == "cancel_requested"
        finally:
            resume.set()
        assert finish(jobs, http, identifier, "cancelled")["run_id"] is None
        trusted = source_evidence._CARD_SHA256

        def invalidate_proof(point):
            if point == "child_exited":
                patch.setattr(source_evidence, "_CARD_SHA256", "0" * 64)

        jobs.hook = invalidate_proof
        drift = http.post(post_job, json=request, headers={**headers, "Idempotency-Key": "drift"})
        assert drift.status_code == 202, drift.text
        drift_job = finish(jobs, http, drift.json()["data"]["job_id"], "failed")
        assert drift_job["run_id"] is None and drift_job["error_code"] == "study_evidence_changed"
        patch.setattr(source_evidence, "_CARD_SHA256", trusted)
        jobs.hook = lambda _: None
        response = http.post(post_job, json=request, headers=locked)
        assert response.status_code == 202, response.text
        identifier = response.json()["data"]["job_id"]
        terminal = finish(jobs, http, identifier, "succeeded")
        path = BASE + "/history/" + terminal["run_id"]
        outcomes = path + "/outcomes"
        detail = read(http, path)
        assert (
            detail["record"]["mode"] == "native" and detail["protocol_id"] == proof["protocol_id"]
        )
        assert detail["outcome_count"] > 100 and "parquet" not in canonical(detail)
        page = read(http, outcomes)
        assert len(page["rows"]) == 100 and page["content_bytes"] <= 256 * 1024
        assert page["content_bytes"] == sum(
            len(canonical(row).encode()) + 1 for row in page["rows"]
        )
        assert read(http, outcomes, params={"cursor": page["next_cursor"]})["offset"] == 100
        assert http.get(outcomes, params={"limit": 101}).status_code == 422
        foreign = BASE + f"/history/{synthetic['id']}"
        assert read(http, foreign)["record"]["mode"] == "synthetic"
        assert (
            http.get(foreign + "/outcomes", params={"cursor": page["next_cursor"]}).status_code
            == 400
        )
        assert (
            read(http, LEGACY + "/history/" + legacy_row["id"])["output"]
            == example_result().payload()
        )
        assert http.get(LEGACY + "/history/" + terminal["run_id"]).status_code == 404
        assert http.get(LEGACY + "/jobs/" + identifier).status_code == 404
        assert (
            http.post(post_job, json=request | {"side": "low"}, headers=locked).status_code == 409
        )

    with client(owner, None) as (http, _, headers):
        assert read(http, path) == detail
        assert read(http, outcomes) == page
        assert (
            http.post(
                post_job, json=request, headers={**headers, "Idempotency-Key": "native"}
            ).json()["data"]
            == terminal
        )
        records = {run["mode"]: run for run in read(http, BASE + "/history")["runs"]}
        assert records.keys() == {"native", "synthetic"}
        assert records["native"] == detail["record"]
        assert records["native"]["summary"] == {
            "market": "crypto",
            "symbol": "BTCUSDT",
            "instrument_market": "spot",
            "timeframe_s": request["timeframe_s"],
            "series_family": None,
            "rule": request.get("direction") or request["side"],
            "start_us": request["start_us"],
            "end_us": request["end_us"],
            "horizons_us": request["horizons_us"],
        }
        assert records["synthetic"]["summary"] is None
        assert (
            http.post(preflight, json=request, headers=headers).json()["data"]["reason"]
            == "native_store_unconfigured"
        )

    with client(owner, None) as (http, jobs, _):
        statistics = read(http, path + "/statistics")
        assert statistics["record"] == detail["record"]
        assert statistics["outcome_count"] == detail["outcome_count"]
        with jobs.store.db() as db:
            db.execute("UPDATE study_jobs SET run_id=? WHERE id=?", (synthetic["id"], identifier))
        mismatch = http.get(path + "/statistics")
        assert "study_unavailable" in mismatch.text and "data" not in mismatch.json()


def fvg_scenario(tmp, patch):
    prices = (100, 101, 103, 110, 105, 100, 90, 92, 96, 96, 97)
    owner, market, swing, card, _, _ = fixture(
        tmp,
        patch,
        rows=[
            row(event_id=str(slot), price=str(price), qty="1", offset=slot * 60000 + 1)
            for slot, price in (
                *enumerate(prices),
                *((i, 200 + i) for i in range(20, 1050)),
            )
        ],
    )
    card["span"]["end_us"] = str(START + 1050 * MINUTE)
    card["witness"] = "provider-source"
    # Both worker processes use the same disposable trust anchor for these synthetic rows.
    card_path = Path(source_evidence.__file__).with_name("source-qualification-v1.json")
    resolver = card_path.with_name("source_evidence.py")
    raw = canonical(card).encode()
    trusted, new = (
        hashlib.sha256(card_path.read_bytes()).hexdigest(),
        hashlib.sha256(raw).hexdigest(),
    )
    resolver.write_text(resolver.read_text().replace(trusted, new))
    card_path.write_bytes(raw)
    patch.setattr(source_evidence, "_CARD", card_path)
    patch.setattr(source_evidence, "_CARD_SHA256", new)

    swing.update(
        end_us=str(START + 11 * MINUTE),
        horizons_us=[str(MINUTE)],
        controls_us=[str(START + MINUTE)],
    )
    formation = {k: v for k, v in swing.items() if k not in {"left", "right", "side"}}
    formation.update(rule="strict-three-candle-fvg-v1")
    preflight, job_url = BASE + "/preflight", BASE + "/jobs"
    saved = []
    # Same timestamp, decreasing UUIDs force rank to differ from publication order.
    identifiers = iter(UUID(int=i) for i in range(10, 1, -1))
    patch.setattr(study_history, "uuid4", lambda: next(identifiers))
    patch.setattr(study_history, "time", SimpleNamespace(time_ns=lambda: START * 1000))

    with client(owner, market) as (http, jobs, headers):

        def key(name):
            return {**headers, "Idempotency-Key": name}

        def inspect(body):
            response = http.post(preflight, json=body, headers=headers)
            assert response.status_code == 200, response.text
            proof = response.json()["data"]
            assert proof["available"], proof
            return proof

        def start(body, name, state="succeeded"):
            response = http.post(job_url, json=body, headers=key(name))
            assert response.status_code == 202, response.text
            return finish(jobs, http, response.json()["data"]["job_id"], state)

        bull, bear = (formation | {"direction": direction} for direction in ("bullish", "bearish"))
        swing_proof, bull_proof, bear_proof = map(inspect, (swing, bull, bear))
        for field in ("protocol_id", "input_ref_id"):
            assert len({proof[field] for proof in (swing_proof, bull_proof, bear_proof)}) == 3
        quality = bull_proof["quality_sha256"]
        assert quality == bear_proof["quality_sha256"] == swing_proof["quality_sha256"]
        for bad in (
            formation,
            bull | {"rule": "unknown"},
            bull | {"direction": "high"},
            bull | {"left": "1"},
            bull | {"side": "high"},
            swing | {"direction": "bullish"},
            bull | {"end_us": 42},
            bull | {"end_us": str(START + (MAX_NATIVE_BARS + 1) * MINUTE)},
        ):
            assert http.post(preflight, json=bad, headers=headers).status_code == 422
            assert http.post(job_url, json=bad, headers=key("bad")).status_code == 422
        for bad in (bull | {"quality_sha256": "0" * 64}, bull | {"manifest_sha256": "0" * 64}):
            assert http.post(job_url, json=bad, headers=key("bad")).status_code == 409
        assert http.post(job_url, json=bull, headers=key("bad")).status_code == 409

        def lock(body, proof=None):
            return body | {"quality_sha256": (proof or inspect(body))["quality_sha256"]}

        def snapshot(terminal):
            path = BASE + "/history/" + terminal["run_id"]
            result = tuple(read(http, path + suffix) for suffix in ("", "/outcomes", "/statistics"))
            saved.append((path, result))
            return result

        # This slice uses the existing native runner even when no formation is observed.
        sparse = bear | {"end_us": str(START + 4 * MINUTE), "controls_us": []}
        zero, page, stats = snapshot(start(lock(sparse), "empty"))
        assert zero["outcome_count"] == stats["outcome_count"] == 0
        assert not page["rows"] and page["next_cursor"] is None
        assert all(cell["mean_return"] is None for cell in stats["cells"])
        assert (stats["trial_rank"], stats["trials_in_snapshot"], stats["trials_on_revision"]) == (
            1,
            1,
            1,
        )

        snapshot(start(lock(swing, swing_proof), "swing"))
        expected = {
            "bullish": [(1, 103, 110), (2, 110, 105), (3, 105, 100), (7, 96, 96), (8, 96, None)],
            "bearish": [(4, 100, 90), (5, 90, 92), (6, 92, 96)],
        }
        for body, proof in ((bull, bull_proof), (bear, bear_proof)):
            direction = body["direction"]
            posted = lock(body, proof)
            terminal = start(posted, direction)
            detail, page, stats = snapshot(terminal)
            spec = detail["protocol"]["series"]["spec"]
            assert spec == {"timeframe_s": "60", "direction": direction, "algorithm": body["rule"]}
            assert detail["protocol_id"] == proof["protocol_id"]
            assert detail["input_ref_id"] == proof["input_ref_id"]
            assert stats["record"] == detail["record"]
            assert detail["outcome_count"] == stats["outcome_count"] == len(expected[direction]) + 1
            assert page["content_bytes"] == sum(
                len(canonical(r).encode()) + 1 for r in page["rows"]
            )
            control = next(r for r in page["rows"] if r["cohort"] == "control")
            assert control["return_ratio"] == "0.010000000000" and not control["input_refs"]
            events = [r for r in page["rows"] if r["cohort"] == "event"]
            rounded = []
            for event, (index, start_price, end_price) in zip(
                events, expected[direction], strict=True
            ):
                marker = START + index * MINUTE
                confirm = marker + 2 * MINUTE
                assert event["event_time_us"] == str(marker)
                assert event["available_at_us"] == event["start"]["available_at_us"] == str(confirm)
                assert Fraction(event["start"]["price"]) == start_price
                if end_price is None:
                    assert event["reason"] == "horizon_outside_range"
                    assert event["end"] is event["return_ratio"] is None
                else:
                    units = round(Fraction(end_price - start_price, start_price) * 10**12)
                    rounded.append(units)
                    assert event["reason"] is None
                    assert event["end"]["available_at_us"] == str(confirm + MINUTE)
                    assert Fraction(event["end"]["price"]) == end_price
                    assert Fraction(event["return_ratio"]) == Fraction(units, 10**12)
                assert [r["start_us"] for r in event["input_refs"]] == [
                    str(marker - MINUTE),
                    str(marker),
                    str(marker + MINUTE),
                ]
            cell = next(c for c in stats["cells"] if c["cohort"] == "event")
            assert cell["anchors"] == len(events)
            assert cell["eligible"] == len(rounded)
            assert cell["censored"] == len(events) - len(rounded)
            assert Fraction(cell["mean_return"]) == Fraction(
                round(Fraction(sum(rounded), len(rounded))), 10**12
            )
            assert sum(cell[sign]["count"] for sign in ("positive", "negative", "zero")) == len(
                rounded
            )
            assert (
                http.post(job_url, json=posted, headers=key(direction)).json()["data"] == terminal
            )
            opposite = "bearish" if direction == "bullish" else "bullish"
            assert (
                http.post(
                    job_url, json=posted | {"direction": opposite}, headers=key(direction)
                ).status_code
                == 409
            )
            assert http.post(job_url, json=posted, headers=key("swing")).status_code == 409

        # E3-pre: opt-in path outcomes change the protocol, never the legacy rows.
        for bad in ({"upper_bps": "0"}, {"lower_bps": "10000"}, {"upper_bps": 5}, {"x": "1"}):
            assert (
                http.post(preflight, json=bull | {"path": bad}, headers=headers).status_code == 422
            )
        pathed = bull | {"path": {"upper_bps": "500", "lower_bps": "300"}}
        path_proof = inspect(pathed)
        assert path_proof["protocol_id"] != bull_proof["protocol_id"]
        detail, page, _ = snapshot(start(lock(pathed, path_proof), "bull-path"))
        assert detail["protocol"]["path_barriers"] == {"upper_bps": "500", "lower_bps": "300"}
        for event in (r for r in page["rows"] if r["cohort"] == "event"):
            path = event["path"]
            if event["reason"] is not None:
                assert path == {
                    "mfe_ratio": None,
                    "mae_ratio": None,
                    "touch": None,
                    "touch_available_at_us": None,
                    "reason": "outcome_unavailable",
                }
                continue
            begin, end = Fraction(event["start"]["price"]), Fraction(event["end"]["price"])
            # One-minute horizon: the path is the end bar, a single trade at the close.
            assert Fraction(path["mfe_ratio"]) == Fraction(
                round(max(end / begin - 1, 0) * 10**12), 10**12
            )
            assert Fraction(path["mae_ratio"]) == Fraction(
                round(min(end / begin - 1, 0) * 10**12), 10**12
            )
            touch = (
                "upper"
                if end >= begin * Fraction(105, 100)
                else "lower"
                if end <= begin * Fraction(97, 100)
                else "none"
            )
            assert path["touch"] == touch and path["reason"] is None
            at = event["end"]["available_at_us"] if touch != "none" else None
            assert path["touch_available_at_us"] == at
        assert {r["path"]["touch"] for r in page["rows"] if r["reason"] is None} >= {"upper"}

        ready, release = Event(), Event()

        def pause(point):
            if point == "child_started":
                ready.set()
                assert release.wait(10)

        jobs.hook = pause
        response = http.post(job_url, json=lock(bull, bull_proof), headers=key("cancel-fvg"))
        assert response.status_code == 202, response.text
        identifier = response.json()["data"]["job_id"]
        try:
            assert ready.wait(10)
            assert (
                http.post(job_url + "/" + identifier + "/cancel", json={}, headers=headers).json()[
                    "data"
                ]["state"]
                == "cancel_requested"
            )
        finally:
            release.set()
        assert finish(jobs, http, identifier, "cancelled")["run_id"] is None
        jobs.hook = lambda _: None

        dense = bull | {
            "start_us": str(START + 20 * MINUTE),
            "end_us": str(START + 1050 * MINUTE),
            "controls_us": [],
        }
        failed = start(lock(dense), "fvg-limit", "failed")
        assert failed["run_id"] is None and failed["error_code"] == "study_result_limit"
        assert len(read(http, BASE + "/history")["runs"]) == len(saved)
        repo = tmp / "fvg-backup"
        with jobs.store.heavy:
            backup_id = backup.create_owned(owner, market, repo, scope="application")["snapshot_id"]

    restored = tmp / "restored"
    backup.restore(repo, backup_id, restored)
    for retained in (owner, restored / "owner"):
        with client(retained, None) as (http, _, headers):
            for i, (path, (detail, page, stats)) in enumerate(saved):
                assert read(http, path) == detail
                assert read(http, path + "/outcomes") == page
                expected = {
                    "trial_rank": 1 if i == 1 else (4 if i == 0 else 5 - i),
                    "trials_in_snapshot": 1 if i == 1 else 4,
                    "trials_on_revision": 5,
                }
                assert read(http, path + "/statistics") == stats | expected
            assert (
                http.post(
                    job_url, json=posted, headers={**headers, "Idempotency-Key": direction}
                ).json()["data"]
                == terminal
            )


def baseline_scenario(tmp, patch):
    prices = (100, 101, 103, 110, 105, 100, 90, 92, 96, 96, 97)
    owner, market, swing, card, _, _ = fixture(
        tmp,
        patch,
        rows=[
            row(event_id=str(i), price=str(prices[i % len(prices)]), qty="1", offset=i * 60000 + 1)
            for i in range(120)
        ],
    )
    card["span"]["end_us"] = str(START + 120 * MINUTE)
    card["witness"] = "provider-source"
    card_path = Path(source_evidence.__file__).with_name("source-qualification-v1.json")
    resolver = card_path.with_name("source_evidence.py")
    raw = canonical(card).encode()
    old_hash = hashlib.sha256(card_path.read_bytes()).hexdigest()
    new_hash = hashlib.sha256(raw).hexdigest()
    resolver.write_text(resolver.read_text().replace(old_hash, new_hash))
    card_path.write_bytes(raw)
    patch.setattr(source_evidence, "_CARD", card_path)
    patch.setattr(source_evidence, "_CARD_SHA256", new_hash)

    swing.update(
        end_us=str(START + 11 * MINUTE),
        horizons_us=[str(MINUTE)],
        controls_us=[str(START + MINUTE)],
        max_delay_us="0",
    )
    fvg = {k: v for k, v in swing.items() if k not in {"side", "left", "right"}}
    fvg.update(rule="strict-three-candle-fvg-v1", direction="bullish")
    saved = {}
    with client(owner, market) as (http, jobs, headers):

        def post(url, body, key=None, status=200):
            keyed = headers if key is None else {**headers, "Idempotency-Key": key}
            response = http.post(url, json=body, headers=keyed)
            assert response.status_code == status, response.text
            return response.json().get("data")

        def start(body, key, state="succeeded"):
            proof = post(BASE + "/preflight", body)
            assert proof["available"], proof
            admission = post(
                BASE + "/jobs", body | {"quality_sha256": proof["quality_sha256"]}, key, 202
            )
            return proof, finish(jobs, http, admission["job_id"], state)

        for name, body in (("swing", swing), ("fvg", fvg)):
            for value in (False, None, 1):
                bad = body | {"baseline": value}
                post(BASE + "/preflight", bad, status=422)
                post(BASE + "/jobs", bad, "bad", 422)
            old = post(BASE + "/preflight", body)
            proof, job = start(body | {"baseline": True}, name)
            assert proof["protocol_id"] != old["protocol_id"]
            assert proof["input_ref_id"] == old["input_ref_id"]
            url = BASE + "/history/" + job["run_id"]
            detail, page, stats = saved[url] = [
                read(http, url + suffix) for suffix in ("", "/outcomes", "/statistics")
            ]
            assert detail["protocol"]["baseline"] is True
            rows = [row for row in page["rows"] if row["cohort"] == "baseline"]
            assert [int(row["event_time_us"]) for row in rows] == [
                START + i * MINUTE for i in (1, 3, 5, 7, 9)
            ]
            assert all(row["start"]["available_at_us"] == row["event_time_us"] for row in rows)
            assert {c["cohort"] for c in stats["cells"]} == {"event", "control", "baseline"}
            control_comparison, baseline_comparison = stats["comparisons"]
            assert control_comparison["control_eligible"] == 1
            assert baseline_comparison["comparison_cohort"] == "baseline"
            assert baseline_comparison["baseline_eligible"] == 5
            assert Fraction(baseline_comparison["mean_difference"]) == Fraction(
                round(
                    (
                        Fraction(stats["cells"][0]["mean_return"])
                        - Fraction(stats["cells"][2]["mean_return"])
                    )
                    * 10**12
                ),
                10**12,
            )

        # B2-R2-01: both opt-ins in one native run, through HTTP detail, outcomes and statistics.
        barriers = {"upper_bps": "150", "lower_bps": "100"}
        _, job = start(swing | {"baseline": True, "path": barriers}, "both")
        url = BASE + "/history/" + job["run_id"]
        detail, page, stats = saved[url] = [
            read(http, url + suffix) for suffix in ("", "/outcomes", "/statistics")
        ]
        assert detail["protocol"]["baseline"] is True
        assert detail["protocol"]["path_barriers"] == barriers
        assert {row["cohort"] for row in page["rows"]} == {"event", "control", "baseline"}
        assert all(set(row["path"]) >= {"mfe_ratio", "mae_ratio", "touch"} for row in page["rows"])
        baseline_rows = [row for row in page["rows"] if row["cohort"] == "baseline"]
        assert len(baseline_rows) == 5
        assert any(row["path"]["touch"] is not None for row in baseline_rows)
        assert [c.get("comparison_cohort", "control") for c in stats["comparisons"]] == [
            "control",
            "baseline",
        ]
        assert stats["trials_in_snapshot"] == 2 and stats["trial_rank"] == 2

        post(LEGACY + "/preflight", swing | {"baseline": True}, status=422)
        post(LEGACY + "/jobs", swing | {"baseline": True}, "legacy", 422)
        post(BASE + "/jobs", {"size": 16, "batch": 8, "baseline": True}, "synthetic", 422)
        pending = swing | {
            "baseline": True,
            "end_us": str(START + 120 * MINUTE),
            "horizons_us": [str(i * MINUTE) for i in range(20, 28)],
            "controls_us": [str(START + i * MINUTE) for i in range(1, 18)],
        }
        _, failed = start(pending, "baseline-pending", "failed")
        assert failed["run_id"] is None and failed["error_code"] == "study_pending_limit"
        assert len(read(http, BASE + "/history")["runs"]) == len(saved)
        repo = tmp / "baseline-backup"
        with jobs.store.heavy:
            backup_id = backup.create_owned(owner, market, repo, scope="application")["snapshot_id"]

    restored = tmp / "restored"
    backup.restore(repo, backup_id, restored)
    with client(restored / "owner", None) as (http, jobs, _):
        for url, (detail, page, stats) in saved.items():
            assert read(http, url) == detail
            assert read(http, url + "/outcomes") == page
            # Trial counts are read at viewing time; the restored ledger holds three runs.
            counts = ("trials_in_snapshot", "trial_rank", "trials_on_revision")
            restored_stats = read(http, url + "/statistics")
            assert restored_stats["trials_on_revision"] == 3
            assert {k: v for k, v in restored_stats.items() if k not in counts} == {
                k: v for k, v in stats.items() if k not in counts
            }

        # A previous-generation closure must fail even when the outer SHA matches.
        identifier = next(iter(saved)).rsplit("/", 1)[-1]
        root = jobs.store.root
        source_file = root / "research-v2" / identifier / "source.json"
        source = json.loads(source_file.read_bytes())
        del source[study_history.BASELINE_SOURCE]
        previous = canonical(source).encode()
        source_file.write_bytes(previous)
        ledger = study_history._load_run(root, identifier, version=2)
        ledger["source_sha256"] = hashlib.sha256(previous).hexdigest()
        with raises(ValueError, match="study_source_format"):
            study_history.verify_record(root, ledger)
        run = json.loads(source_file.with_name("run.json").read_bytes())
        with raises(ValueError, match="study_source_format"):
            study_history._transport_execution(
                run["execution"], run["artifact"], study_history.Provenance(previous, "{}")
            )


def crypto_2026_scenario(tmp, patch):
    """The reserved year is a rule of FX: a study of BTC in 2026 is checked and saved as before."""
    owner, market, swing, card, _, _ = fixture(tmp, patch, day="2026-03-02")
    assert int(card["span"]["start_us"]) > trials.RESERVED.start_us
    assert card["binding"]["identity"]["instrument"]["symbol"] == "BTCUSDT"
    card_path = Path(source_evidence.__file__).with_name("source-qualification-v1.json")
    resolver = card_path.with_name("source_evidence.py")
    raw = canonical({**card, "witness": "provider-source"}).encode()
    old_hash = hashlib.sha256(card_path.read_bytes()).hexdigest()
    new_hash = hashlib.sha256(raw).hexdigest()
    resolver.write_text(resolver.read_text().replace(old_hash, new_hash))
    card_path.write_bytes(raw)
    patch.setattr(source_evidence, "_CARD", card_path)
    patch.setattr(source_evidence, "_CARD_SHA256", new_hash)
    shift = int(card["span"]["start_us"]) - START
    body = swing | {key: str(int(swing[key]) + shift) for key in ("start_us", "end_us")}
    body["controls_us"] = [str(int(at) + shift) for at in swing["controls_us"]]
    with client(owner, market) as (http, jobs, headers):
        proof = http.post(BASE + "/preflight", json=body, headers=headers).json()["data"]
        assert proof["available"], proof
        body["quality_sha256"] = proof["quality_sha256"]
        keyed = {**headers, "Idempotency-Key": "crypto-2026"}
        admission = http.post(BASE + "/jobs", json=body, headers=keyed)
        assert admission.status_code == 202, admission.text
        job = finish(jobs, http, admission.json()["data"]["job_id"], "succeeded")
        rows = read(http, f"{BASE}/history/{job['run_id']}/outcomes")["rows"]
        assert rows and all(int(row["event_time_us"]) >= int(body["start_us"]) for row in rows)


if __name__ == "__main__":
    with MonkeyPatch.context() as patch:
        runner = {
            "fvg": fvg_scenario,
            "swing": scenario,
            "baseline": baseline_scenario,
            "crypto-2026": crypto_2026_scenario,
        }[sys.argv[2]]
        runner(Path(sys.argv[1]), patch)
