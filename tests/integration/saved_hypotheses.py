"""Saved runs written directly: a verified artifact and its rows, without a calculation."""

import gzip
import hashlib
import json
from uuid import UUID, uuid4

from liqva import hypothesis_history as history
from liqva.hypothesis_run import HypothesisRequest
from liqva.study_worker import encoded

BODY = {
    "series_family": "fx-m1-bid-v1",
    "series_id": "s2_" + "0" * 64,
    "revision_id": "10000000-0000-4000-8000-000000000000",
    "manifest_sha256": "0" * 64,
    "start_us": "1735689600000000",
    "end_us": "1767218400000000",  # 2025-01-01 .. 2025-12-31 22:00
    "direction": "long",
    "zone_tf_s": 300,
}


def interval(low, high):
    known = low is not None
    return {
        "compared": 100 if known else 0,
        "difference_pp": low,
        "difference_ci_low_pp": low,
        "difference_ci_high_pp": high,
    }


def saved_value(comparison, *, symbol="EURUSD", **request):
    req = HypothesisRequest.model_validate({**BODY, **request})
    value = {
        "format": "fx-hypothesis-v1",
        "events_sha256": hashlib.sha256(b"").hexdigest(),
        "event_count": 0,
        "request": req.model_dump(),
        "spec_id": req.spec().spec_id,
        "source": {"dataset": {"identity_json": json.dumps({"instrument": {"symbol": symbol}})}},
        "summary": {"candidates": 0, "terminal": {"reached": 0}},
    }
    if req.years:
        row = {key: value[key] for key in ("events_sha256", "event_count", "summary")}
        value = {
            **{key: item for key, item in value.items() if key != "events_sha256"},
            "format": history.YEARS_FORMAT,
            "years": [{**row, "year": year} for year in req.years],
        }
    # A result saved before comparisons existed has no such key at all.
    return value if comparison == "absent" else {**value, "comparison": comparison}


def layered_value(alone, layers, both=None, **request):
    """With layers: every one is a timeframe, a condition, a number and what its interval said."""
    context = [dict(zip(("timeframe_s", "condition", "bars"), layer)) for layer in layers]
    value = saved_value({"entries": 0, **alone}, context=context, **request)
    value["context"] = {
        "layers": [
            {**row, "groups": {"match": match}}
            for row, (*_, match) in zip(value["request"]["context"], layers, strict=True)
        ],
        **({} if both is None else {"both": {"groups": {"match": both}}}),
        "entries": 0,
        "evidence_sha256": hashlib.sha256(b"").hexdigest(),
    }
    return value


def in_r(comparison):
    """The same interval as the main number of trades after the spread."""
    low, high = (comparison[f"difference_ci_{edge}_pp"] for edge in ("low", "high"))
    main = {"difference_r": low, "difference_ci_low_r": low, "difference_ci_high_r": high}
    mean = {"mean_r": low, "mean_ci_low_r": low, "mean_ci_high_r": high}
    return {"trades": 0, "net": {**mean, "against_random": main}}


def planned_value(alone, plan, layers=(), both=None, **request):
    """With a plan: a run and its groups are told in R."""
    empty = hashlib.sha256(b"").hexdigest()
    if layers:
        value = layered_value(alone, layers, both, plan=plan, **request)
        rows = [*value["context"]["layers"], *([] if both is None else [value["context"]["both"]])]
        for row in rows:
            row["groups"]["match"] = in_r(row["groups"]["match"])
    else:
        value = saved_value(alone, plan=plan, **request)
    del value["comparison"]
    return {**value, "trades": {**in_r(alone), "entries": 0, "evidence_sha256": empty}}


def save(store, value, created_us, identifier=None, key=None, evidence=None):
    """`evidence` has the lines of the files with trades and layers; without it they are empty."""
    evidence = evidence or {}
    identifier = str(UUID(int=identifier)) if identifier is not None else str(uuid4())
    stage = store.root / "hypotheses" / (".stage-" + identifier)
    stage.mkdir(parents=True)
    body = encoded(value["request"])
    history.put(stage / "request.json", body)
    history.put(stage / "source.json", b"{}")
    years = value["request"].get("years")
    for name in map(history.year_file, years) if years else ("events.jsonl",):
        history.put(stage / name, gzip.compress(b"", mtime=0) if years else b"")
    if "context" in value:
        lines = evidence.get("context", b"")
        history.put(stage / history.CONTEXT_FILE, gzip.compress(lines, mtime=0))
    if "trades" in value:
        lines = evidence.get("trades", b"")
        history.put(stage / history.TRADES_FILE, gzip.compress(lines, mtime=0))
    history.put(stage / "result.json", encoded(value))
    sha = history.publish(stage, identifier)
    with store.db() as db:
        db.execute("INSERT INTO hypothesis_runs VALUES(?,?,?)", (identifier, sha, created_us))
        db.execute(
            "INSERT INTO hypothesis_jobs VALUES(?,?,?,'succeeded',?,?,NULL,NULL,?)",
            (
                identifier,
                key or identifier,
                hashlib.sha256(body).hexdigest(),
                created_us,
                created_us,
                identifier,
            ),
        )
    return identifier


def unfinished(store, state, created_us):
    identifier = str(uuid4())
    with store.db() as db:
        db.execute(
            "INSERT INTO hypothesis_jobs VALUES(?,?,?,?,?,?,NULL,NULL,NULL)",
            (identifier, identifier, "0" * 64, state, created_us, created_us),
        )
