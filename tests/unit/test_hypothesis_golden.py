"""Digests recorded from the code before setups were separated (main at 3c0bb5b)."""

from dataclasses import asdict, replace
import hashlib
from random import Random

import pytest

from liqva.domain.hypothesis import evaluate
from liqva.domain.hypothesis_types import HypothesisSpec, _wire
from liqva.hypothesis_run import report
from liqva.study_worker import encoded
from tests.unit.test_hypothesis import FORM, IDLE, REJECTION, RETURN, STEP, TARGET, sample
from tests.unit.test_hypothesis_oracle import generated

TUNED = {
    "return_bars": 9,
    "rejection_bars": 4,
    "target_bars": 7,
    "swing_left": 1,
    "swing_right": 3,
    "wick_numerator": 1,
    "wick_denominator": 3,
}
# spec_id, events.jsonl, summary, canonical result
GOLDEN = {
    ("long", 300, "usual"): [
        "9fbde28bcb01dd45899c",
        "9c2584fa61df1f4b6a6c",
        "20c2df99a0fb73545987",
        "ea73e0b6436022c18cd8",
    ],
    ("long", 300, "tuned"): [
        "9f61e8cfbbf07932abb7",
        "a54237abd7d629dc2e36",
        "615d75327f2ddc5e7971",
        "28a97097e991ce4b7c12",
    ],
    ("long", 3600, "usual"): [
        "1d2768ac7d07c697586f",
        "323474b3f2dcdbbd71c1",
        "7fef54221b70bda64cb8",
        "8a5d11318788266b98a7",
    ],
    ("long", 3600, "tuned"): [
        "5c7d1ee327d0e6c7bcdf",
        "270c2ec8145bae267159",
        "9c0fac3c9ff014871454",
        "c1fe4776a84195158127",
    ],
    ("short", 300, "usual"): [
        "3e6358f8a37b17ec20f9",
        "f1215d795c7e8044971f",
        "20c2df99a0fb73545987",
        "82b438c7481e955d59b5",
    ],
    ("short", 300, "tuned"): [
        "c6692e427e1c86e3497e",
        "43b76515f3a05591465d",
        "615d75327f2ddc5e7971",
        "8a9119cd489a6c565188",
    ],
    ("short", 3600, "usual"): [
        "d5f3b727822346cf51b0",
        "d59a3336530854eba2ab",
        "7fef54221b70bda64cb8",
        "fceafbd88a0506a5a384",
    ],
    ("short", 3600, "tuned"): [
        "06b21bad34c64a03f2a4",
        "29c4376798e3787ca9ad",
        "9c0fac3c9ff014871454",
        "f56f807eb573db123739",
    ],
}


def inputs(direction, tf):
    """Fifty hours with patterns, late releases, one gap, one exclusion and one closed hour."""
    rng = Random(20261222)
    candles = generated(rng, 600)
    for start in range(24, 560, 60):
        candles[start : start + 6] = FORM + [RETURN, REJECTION, TARGET]
    # Hourly zones: one candle of the pattern per hour. They end at the target, a gap, a closure.
    hourly = [FORM[i // 12] for i in range(36)]
    candles[300:340] = hourly + [IDLE, RETURN, REJECTION, TARGET]
    candles[96:144] = hourly + [IDLE] * 12
    candles[372:420] = hourly + [IDLE] * 12
    late = {i: rng.choice([STEP // 5, STEP, 2 * STEP]) for i in range(5, 600, 11)}
    delays, previous = {}, 0
    for i in range(600):
        previous = max(previous, (i + 1) * STEP + late.get(i, 0))
        delays[i] = previous - (i + 1) * STEP
    closed = set(range(420, 432))
    obs, rows = sample(candles, direction=direction, delays=delays, gaps={137}, bad={251, *closed})
    hours = [candles[i : i + 12] for i in range(0, 600, 12)]
    zone, zrows = sample(
        [(h[0][0], max(b[1] for b in h), min(b[2] for b in h), h[-1][3]) for h in hours],
        direction=direction,
        tf=3600,
        delays={27: STEP // 5},
        bad={11, 20, 35},
    )

    def reasons(row, index, span):
        if index in span:
            value = replace(row.value, bar=replace(row.value.bar, reasons="declared_closed"))
            return replace(row, value=value)
        return row

    rows = [reasons(r, (r.event_time_us - rows[0].event_time_us) // STEP, closed) for r in rows]
    zrows = [reasons(r, i, {35}) for i, r in enumerate(zrows)]
    return (obs, rows) if tf == 300 else (obs, rows, zone, zrows)


@pytest.mark.parametrize("direction", ["long", "short"])
@pytest.mark.parametrize("tf", [300, 3600])
@pytest.mark.parametrize("name,options", [("usual", {}), ("tuned", TUNED)])
def test_first_setup_is_byte_identical(direction, tf, name, options):
    obs, rows, *hour = inputs(direction, tf)
    spec = HypothesisSpec(direction=direction, zone_tf_s=tf, **options)
    result = evaluate(
        spec,
        obs,
        rows,
        as_of_us=rows[-1].available_at_us,
        **({"zone_series": hour[0], "zone_bars": hour[1]} if hour else {}),
    )
    terminal = result.summary().terminal
    assert options or (terminal["reached"] and terminal["market_closed"] and terminal["unknown"])
    events = b"".join(encoded(_wire(asdict(e))) + b"\n" for e in result.events)
    parts = (spec.spec_id.encode(), events, encoded(report(result)), result.canonical())
    digests = [hashlib.sha256(part).hexdigest()[:20] for part in parts]
    assert digests == GOLDEN[direction, tf, name]
