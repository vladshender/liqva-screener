"""E-R4: detector registry keeps identities byte-stable and admits a new rule without
consumer changes (LQA-04, R51-01..03)."""

import hashlib
import json
from dataclasses import asdict, dataclass, replace
from itertools import batched, chain
from typing import Literal

import pytest
from test_event_study import B, M, fixture, protocol

from liqva import study_artifact as artifact, study_history as history
from liqva import study_stream_transport as wire
from liqva.domain import event_source
from liqva.domain.event_study import StudyProtocol
from liqva.domain.features import BarRecord, BarRef, BarSeriesRef
from liqva.domain.fvg import FvgSeriesRef, FvgSpec
from liqva.domain.v2 import TimeRange, digest
from liqva.study_history import Provenance
from liqva.study_job_contract import (
    STUDY_RULES,
    FvgStudyRequest,
    NativeStreamJob,
    StreamedStudyRequest,
    request_rule,
    study_rule,
)
from liqva.study_worker import BarFile

PRICES = (100, 101, 103, 110, 105, 100, 90, 92, 96, 96, 97, 120, 100, 110, 100, 90, 90)
END = B + len(PRICES) * M


def sha(raw: bytes) -> str:
    return hashlib.sha256(raw).hexdigest()


def cases():
    swing, records = fixture(PRICES)
    base = protocol(swing, horizons=(M, 2 * M), end=END, controls=(B + 4 * M + 7,))
    yield "swing", base, records
    for direction in ("bullish", "bearish"):
        fvg = replace(base, series=FvgSeriesRef(swing.bars, FvgSpec(60, direction)))
        yield f"fvg-{direction}", fvg, records


# Frozen from pre-refactor main 46f8e6b (PR #51 merge) with the same inputs; E-R4 must not
# change protocol/input identities, artifact bytes or staged worker input bytes.
GOLDEN = {
    "swing": (
        "study-protocol_adbe12b773440d0400377d326fb40e5f8b2c3f7961ad89dfac69884ee7027cef",
        "study-input_39ee179bf99ac979a3c4a53aa9339418e601ead297f6fa8338bd1bbb5c9ec038",
        "35d67ee8e17b69023561711be87af17cae2740cf888fb7c178bfd46cd21f4621",
        "996d3d41ce378bb7fcbc2e79b4d02ff3dccdf11e4c3e134b95df239ad388226c",
        "111c212d0167e2731edd1e28287fd815623cb835671cd57a7a7c1d606728783a",
    ),
    "fvg-bullish": (
        "study-protocol_62d72ea6fe699f0d5f2bdbb1d3298b9461c54fbf74329746984af30ca471b68a",
        "study-input_da9640e4089bde631a7fd59e24d99c933755e5b67d4c84ebefe577adc9bae967",
        "a58647428a79bad163df3f8f10cbef6daa19e9537cdaa62b453ad2a31f5995d9",
        "17189b4cc709447567ae085fd708e887340380e76cfcbb7dcc3c52fb49256749",
        "3fae62413c4d3dcda99f9ccd00bdad87b5e61af4d2aacb966142f4a2b93368a6",
    ),
    "fvg-bearish": (
        "study-protocol_11c54e7a99eec95aff6c991cc6b1e76ba3527a4d50960c77188b5761ac6c1cf2",
        "study-input_04868d236d606dda70dfd5de6e91537e741fe49ff43bf35c1161702422f2e901",
        "c5a5e476e29c74ff0dbf3f08c2adbbfa6b46d34732fa528baebba3ab7865cee9",
        "b188324581fe3a6cad318be197c7f760ae3da72ff6f8d6c772ad57eb981b6176",
        "56bfd8529f17e2d2b3abef132ffe6bedebe18f9d531a5862cfcff9dc64abf803",
    ),
}
GOLDEN_JOBS = {
    "swing": "bfd1fec294d935eefbb54fd78045afbc06ba854e5f24d3c8d08854fb2ef1cc3c",
    "fvg": "8b963f5d4cfe90bbfca84499e28d7f37cc510999d68cc31360afb7e45a6e6641",
}


@pytest.mark.parametrize("name,study,records", list(cases()))
def test_identities_and_bytes_match_pre_registry_golden(tmp_path, name, study, records):
    rule = event_source.detector_for(study.series)
    stage = tmp_path / name
    manifest = artifact.write_artifact(
        stage,
        batched(records, 3),
        rule.results(chain.from_iterable(batched(records, 3)), study.series),
        study,
    )
    assert artifact.verify_artifact(stage) == manifest
    staged = wire.input_bytes(
        study, BarFile(len(PRICES), 700, "0" * 64), 3, Provenance(b"{}", "{}"), native=True
    )
    rows = artifact.read_page(stage).rows
    assert any(json.loads(row)["cohort"] == "event" for row in rows)
    assert (
        study.protocol_id,
        study.input_ref_id,
        sha((stage / "manifest.json").read_bytes()),
        sha((stage / "outcomes.jsonl").read_bytes()),
        sha(staged),
    ) == GOLDEN[name]


@pytest.mark.parametrize("name", ["swing", "fvg"])
def test_native_job_payload_bytes_and_versions_are_frozen(name):
    common = dict(
        series_id="s2_" + "a" * 64,
        revision_id="45a6f41b-044e-4c4c-9141-1f9d5582ecc8",
        manifest_sha256="b" * 64,
        quality_sha256="c" * 64,
        start_us=str(B),
        end_us=str(B + 17 * M),
        timeframe_s="60",
        horizons_us=[str(M)],
        max_delay_us="0",
        controls_us=[],
        overlap="allow",
    )
    study: StreamedStudyRequest | FvgStudyRequest = (
        StreamedStudyRequest(**common, left="1", right="1", side="high")
        if name == "swing"
        else FvgStudyRequest(**common, rule="strict-three-candle-fvg-v1", direction="bullish")
    )
    job = NativeStreamJob(study, "study-protocol_" + "d" * 64, "study-input_" + "e" * 64, "f" * 64)
    payload = job.payload()
    assert sha(artifact._encoded(payload)) == GOLDEN_JOBS[name]
    assert NativeStreamJob.parse(json.loads(json.dumps(payload))) == job
    assert (
        payload["version"]
        == {
            "swing": "native-streamed-study-job-v1",
            "fvg": "native-fvg-streamed-study-job-v1",
        }[name]
    )


def test_rule_registry_is_closed_and_one_to_one():
    assert [r.algorithm for r in STUDY_RULES] == list(event_source.DETECTORS)
    for rule in STUDY_RULES:
        assert study_rule(algorithm=rule.algorithm) is rule
        assert study_rule(job_version=rule.job_version) is rule
        assert study_rule(input_version=rule.input_version) is rule
        assert request_rule(rule.request.model_construct()) is rule
    for bad in ({"algorithm": "eval"}, {"job_version": None}, {"algorithm": 1}):
        with pytest.raises(ValueError, match="unknown_study_rule"):
            study_rule(**bad)
    for selectors in ({}, {"algorithm": STUDY_RULES[0].algorithm, "job_version": "x"}):
        with pytest.raises(ValueError, match="unknown_study_rule"):
            study_rule(**selectors)
    swing, _ = fixture()
    with pytest.raises(ValueError, match="unknown_event_detector"):
        event_source.detector("strict-window-swing-v2")
    for foreign in (object(), swing.bars, replace(swing, spec=FvgSpec(60, "bullish"))):
        with pytest.raises(ValueError, match="unknown_event_detector"):
            event_source.detector_for(foreign)
    with pytest.raises(ValueError, match="invalid_study_protocol"):
        StudyProtocol(swing.bars, TimeRange(B, END), (M,), 0, (), "allow")  # type: ignore[arg-type]


# A detector that exists only in this test: every third bar is an event, confirmed at its
# own close. Registering it must be enough for Event Study, artifact writing and verification.
@dataclass(frozen=True)
class EveryNthSpec:
    timeframe_s: int
    every: int
    algorithm: Literal["test-every-nth-v1"] = "test-every-nth-v1"

    @property
    def config_id(self) -> str:
        return digest("test-every-nth", asdict(self))


@dataclass(frozen=True)
class EveryNthSeries:
    bars: BarSeriesRef
    spec: EveryNthSpec


@dataclass(frozen=True)
class EveryNthResult:
    series: EveryNthSeries
    value: bool
    event_time_us: int
    available_at_us: int
    input_refs: tuple[BarRef, ...]


def every_nth(records, series, *, check=lambda: None):
    for index, record in enumerate(records):
        check()
        assert isinstance(record, BarRecord) and record.available_at_us is not None
        yield EveryNthResult(
            series,
            index % series.spec.every == 0,
            record.event_time_us,
            record.available_at_us,
            (record.input_ref,),
        )


WITNESS = event_source.Detector(
    "test-every-nth-v1",
    EveryNthSeries,
    EveryNthResult,
    lambda spec: (0, 0),
    lambda value: value is True,
    every_nth,
    lambda spec, uint: EveryNthSpec(uint(spec["timeframe_s"]), uint(spec["every"])),
)


def test_new_detector_needs_only_a_registry_entry(tmp_path, monkeypatch):
    monkeypatch.setitem(event_source.DETECTORS, WITNESS.algorithm, WITNESS)
    swing, records = fixture(PRICES)
    series = EveryNthSeries(swing.bars, EveryNthSpec(60, 3))
    study = protocol(series, horizons=(M,), end=END)
    stage = tmp_path / "witness"
    manifest = artifact.write_artifact(
        stage, batched(records, 4), WITNESS.results(iter(records), series), study
    )
    assert artifact.verify_artifact(stage) == manifest
    events = [json.loads(r) for r in artifact.read_page(stage).rows]
    assert [int(r["event_time_us"]) for r in events] == [B + i * M for i in range(0, 17, 3)]
    assert all(len(r["input_refs"]) == 1 for r in events)
    assert manifest["protocol_id"] == study.protocol_id
    # Without the registration the same artifact is no longer an accepted protocol.
    monkeypatch.delitem(event_source.DETECTORS, WITNESS.algorithm)
    with pytest.raises(ValueError):
        artifact.verify_artifact(stage)


def test_source_closure_accepts_only_exact_generations_and_rule_requirements():
    full = history.SOURCE_FILES
    source = dict.fromkeys(full, "")
    pre_baseline = {k: v for k, v in source.items() if k != history.BASELINE_SOURCE}
    pre_path = {k: v for k, v in pre_baseline.items() if k != history.PATH_SOURCE}
    pre_registry = {k: v for k, v in pre_path.items() if k != history.EVENT_SOURCE}
    event_only_missing = {k: v for k, v in source.items() if k != history.EVENT_SOURCE}
    pre_fvg = {k: v for k, v in pre_registry.items() if k != history.FVG_SOURCE}
    fvg_only_missing = {k: v for k, v in source.items() if k != history.FVG_SOURCE}
    fvg = study_rule(algorithm="strict-three-candle-fvg-v1").source_files
    match = history._source_files_match
    assert match(source, full) and match(pre_registry, full) and match(pre_fvg, full)
    assert match(pre_path, full) and not match(event_only_missing, full)
    assert match(pre_baseline, full) and not match(pre_baseline, full, (history.BASELINE_SOURCE,))
    assert match(source, full, fvg) and match(pre_registry, full, fvg)
    assert not match(pre_fvg, full, fvg)  # an FVG run always retained fvg.py
    assert not match(fvg_only_missing, full)  # not an earlier generation
    assert not match({**source, "backend/liqva/extra.py": ""}, full)


def test_bounded_output_exhaustion_is_reported_alike_for_every_native_rule():
    assert "study_pending_limit" in wire.NATIVE_LIMIT_ERRORS
    assert wire.OUTPUT_LIMIT_ERRORS < wire.NATIVE_LIMIT_ERRORS
    assert wire.NATIVE_INPUT_VERSIONS == tuple(r.input_version for r in STUDY_RULES)


def test_native_requests_accept_higher_timeframes_and_legacy_keeps_base_widths():
    """LQA-05: 1h/4h/1d only on native crypto requests; synthetic studies stay 1m/5m/15m."""
    from pydantic import ValidationError

    from liqva.study_job_contract import StudyRequest

    day = 86_400_000_000
    common = dict(
        series_id="s2_" + "a" * 64,
        revision_id="45a6f41b-044e-4c4c-9141-1f9d5582ecc8",
        manifest_sha256="b" * 64,
        start_us=str(B),
        end_us=str(B + 30 * day),
        horizons_us=[str(day)],
        max_delay_us="0",
        controls_us=[],
        overlap="reject",
    )
    for tf in ("3600", "14400", "86400"):
        swing = StreamedStudyRequest(**common, timeframe_s=tf, left="1", right="1", side="high")
        fvg = FvgStudyRequest(
            **common, timeframe_s=tf, rule="strict-three-candle-fvg-v1", direction="bearish"
        )
        assert swing.bar_request().timeframe_s == fvg.bar_request().timeframe_s == int(tf)
        with pytest.raises(ValidationError, match="study_timeframe"):
            StudyRequest(**common, timeframe_s=tf, left="1", right="1", side="high")
    with pytest.raises(ValidationError, match="study_bounds"):
        StreamedStudyRequest(
            **(common | {"start_us": str(B + 3_600_000_000)}),
            timeframe_s="86400",
            left="1",
            right="1",
            side="high",
        )
    with pytest.raises(ValidationError):
        StreamedStudyRequest(**common, timeframe_s="7200", left="1", right="1", side="high")


@pytest.mark.parametrize("version", [[], {}, 1, True, "study-stream-job-v999", ""])
def test_corrupt_or_unknown_ledger_version_fails_closed_with_value_error(version):
    """LQA-R2-07: a damaged discriminator is a controlled ValueError, never a TypeError."""
    from liqva.study_job_contract import parse_stream_request

    with pytest.raises(ValueError):
        parse_stream_request({"version": version})


def test_explicit_null_path_on_legacy_request_is_rejected():
    from pydantic import ValidationError

    from liqva.study_job_contract import StudyRequest

    body = dict(
        series_id="s2_" + "a" * 64,
        revision_id="45a6f41b-044e-4c4c-9141-1f9d5582ecc8",
        manifest_sha256="b" * 64,
        start_us=str(B),
        end_us=str(B + 60 * 60_000_000),
        horizons_us=[str(60_000_000)],
        max_delay_us="0",
        controls_us=[],
        overlap="reject",
        timeframe_s="60",
        left="1",
        right="1",
        side="high",
    )
    assert StudyRequest(**body).path is None
    for path in (None, {"upper_bps": "100"}):
        with pytest.raises(ValidationError, match="study_path_unsupported"):
            StudyRequest(**body, path=path)
    assert StreamedStudyRequest(**body, path=None).path is None


def test_path_run_requires_path_source_in_its_closure():
    """LQA-R2-05: an earlier-generation closure cannot vouch for a path run."""
    from types import SimpleNamespace

    body = dict(
        series_id="s2_" + "a" * 64,
        revision_id="45a6f41b-044e-4c4c-9141-1f9d5582ecc8",
        manifest_sha256="b" * 64,
        start_us=str(B),
        end_us=str(B + 60 * 60_000_000),
        horizons_us=[str(60_000_000)],
        max_delay_us="0",
        controls_us=[],
        overlap="reject",
        timeframe_s="60",
        left="1",
        right="1",
        side="high",
    )
    plain = SimpleNamespace(study=StreamedStudyRequest(**body))
    pathed = SimpleNamespace(study=StreamedStudyRequest(**body, path={"upper_bps": "100"}))
    full = history.SOURCE_FILES
    pre_path = {k: "" for k in full if k not in (history.PATH_SOURCE, history.BASELINE_SOURCE)}
    match = history._source_files_match
    assert history.PATH_SOURCE not in history._required_sources(plain)
    assert history.PATH_SOURCE in history._required_sources(pathed)
    assert match(pre_path, full, history._required_sources(plain))
    assert not match(pre_path, full, history._required_sources(pathed))
    assert match(dict.fromkeys(full, ""), full, history._required_sources(pathed))
    # B2-R2-01: both opt-ins need both files; a closure without the baseline file fails.
    both = SimpleNamespace(
        study=StreamedStudyRequest(**body, path={"upper_bps": "100"}, baseline=True)
    )
    required = history._required_sources(both)
    assert {history.PATH_SOURCE, history.BASELINE_SOURCE} <= set(required)
    pre_baseline = {k: "" for k in full if k != history.BASELINE_SOURCE}
    assert match(pre_baseline, full, history._required_sources(pathed))
    assert not match(pre_baseline, full, required)
