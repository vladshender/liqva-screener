"""Literal fixtures and Fraction oracle independent of production Decimal kernels."""

from dataclasses import replace
from decimal import Decimal, localcontext
from fractions import Fraction

import pytest

from liqva.domain.completed_bars import (
    BarRequest,
    QualityPolicy,
    QualitySpan,
    iter_completed_bars,
)
from liqva.domain.indicators import MINUTE as M
from liqva.domain.v2 import DAY_US, MAX_TIME_US, TimeRange

B = 1735689600000000
BIG = 9007199254740993
FACTS = [
    (B + 1, BIG, Decimal("1.25"), Decimal("0.4"), False),
    (B + 1, BIG + 1, Decimal("2.5"), Decimal("0.1"), True),
    (B + M, 7, Decimal("0.00000003"), Decimal("0.00000002"), True),
    (B + 3 * M, 8, Decimal("3.125"), Decimal("0.16"), False),
]
COMPLETE = QualityPolicy(
    "hand-fixture-v1", (QualitySpan(TimeRange(B, B + 15 * M), "complete", "literal-v1"),)
)


def request(tf=60, start=B, end=B + 15 * M, asof=None, anchor=B, warmup="none", **kw):
    return BarRequest(
        TimeRange(start, end), tf, end if asof is None else asof, anchor, warmup, **kw
    )


def run(facts=FACTS, req=None, quality=COMPLETE):
    return list(
        iter_completed_bars(facts, req or request(), quality, input_scope="hand-six-series-v1")
    )


def test_literal_mixed_all_sell_empty_all_buy_and_exact_counts():
    bars = run(req=request(end=B + 4 * M))
    p = [b.payload() for b in bars]
    assert [
        p[0][k]
        for k in (
            "open",
            "high",
            "low",
            "close",
            "buy_base",
            "sell_base",
            "volume_base",
            "delta_base",
            "quote_volume",
            "delta_percent",
        )
    ] == [
        "1.25",
        "2.5",
        "1.25",
        "2.5",
        "0.40000000",
        "0.10000000",
        "0.50000000",
        "0.30000000",
        "0.7500000000000000",
        "60.000000000000",
    ]
    assert [
        p[1][k] for k in ("buy_base", "sell_base", "delta_base", "quote_volume", "delta_percent")
    ] == ["0.00000000", "0.00000002", "-0.00000002", "0.0000000000000006", "-100.000000000000"]
    assert all(p[2][k] is None for k in ("open", "high", "low", "close", "delta_percent"))
    assert [p[2][k] for k in ("volume_base", "delta_base", "aggregate_event_count")] == [
        "0.00000000",
        "0.00000000",
        "0",
    ]
    assert p[3]["delta_percent"] == "100.000000000000"
    assert [v["cvd_base"] for v in p] == ["0.30000000", "0.29999998", "0.29999998", "0.45999998"]
    assert [v["aggregate_event_count"] for v in p] == ["2", "1", "0", "1"]
    assert all(v["execution_count"] is None for v in p)


@pytest.mark.parametrize("tf", [60, 300, 900])
@pytest.mark.parametrize("batch", [1, 2, 3, 4096])
def test_tf_batch_carry_and_fraction_conservation(tf, batch):
    def source():
        for i in range(0, len(FACTS), batch):
            yield from FACTS[i : i + batch]

    bars = run(source(), request(tf=tf))
    assert bars == run(req=request(tf=tf))
    assert sum(b.bar.aggregate_event_count for b in bars) == 4
    quote = sum(Fraction(b.bar.quote_volume) for b in bars)
    assert quote == Fraction(12500000000000006, 10**16)
    for item in bars:
        bar = item.bar
        assert Fraction(bar.buy_base) + Fraction(bar.sell_base) == Fraction(bar.volume_base)
        assert Fraction(bar.buy_base) - Fraction(bar.sell_base) == Fraction(bar.delta_base)
        assert abs(bar.delta_base) <= bar.volume_base
        if bar.volume_base:
            exact = 100 * Fraction(bar.delta_base) / Fraction(bar.volume_base)
            assert abs(Fraction(item.payload()["delta_percent"]) - exact) <= Fraction(1, 2 * 10**12)
    if tf in (300, 900):
        assert [bars[0].payload()[k] for k in ("open", "high", "low", "close")] == [
            "1.25",
            "3.125",
            "0.00000003",
            "3.125",
        ]


@pytest.mark.parametrize("tf", [300, 900])
def test_unknown_child_and_exclusion_never_fabricate_higher_tf(tf):
    quality = QualityPolicy(
        "missing-child-v1",
        (
            QualitySpan(TimeRange(B, B + 2 * M), "complete", "known-a"),
            QualitySpan(TimeRange(B + 3 * M, B + 15 * M), "complete", "known-b"),
        ),
    )
    unknown = run(req=request(tf=tf), quality=quality)[0].payload()
    assert unknown["coverage"] == "unknown"
    for key in (
        "open",
        "high",
        "low",
        "close",
        "volume_base",
        "delta_base",
        "quote_volume",
        "aggregate_event_count",
        "cvd_base",
    ):
        assert unknown[key] is None
    excluded = replace(
        COMPLETE,
        spans=COMPLETE.spans
        + (QualitySpan(TimeRange(B + 2 * M, B + 2 * M + 1), "excluded", "excluded-v1"),),
    )
    p = run(req=request(tf=tf), quality=excluded)[0].payload()
    assert p["coverage"] == "excluded" and p["volume_base"] is None


def test_anchor_warmup_gaps_exclusions_resets_and_unknown_baseline():
    facts = [(B + i * M, i, Decimal(1), Decimal(1), False) for i in (0, 1, 3, 4, 6, 7)]
    quality = replace(
        COMPLETE,
        spans=COMPLETE.spans
        + (
            QualitySpan(TimeRange(B + 2 * M, B + 3 * M), "unknown", "gap-v1"),
            QualitySpan(TimeRange(B + 5 * M, B + 6 * M), "excluded", "exclude-v1"),
        ),
    )
    values = run(facts, request(end=B + 8 * M, resets_us=(B + 7 * M,)), quality)
    assert [b.payload()["cvd_base"] for b in values] == [
        "1.00000000",
        "2.00000000",
        None,
        "1.00000000",
        "2.00000000",
        None,
        "1.00000000",
        "1.00000000",
    ]
    assert len({values[i].segment_id for i in (0, 3, 6, 7)}) == 4
    assert not values[0].partial_start and all(values[i].partial_start for i in (3, 6, 7))
    facts = [(B + i * M, i, Decimal(1), Decimal(1), False) for i in range(3)]
    no_prefix = request(start=B + M, end=B + 3 * M)
    assert [b.cvd_base for b in run(facts, no_prefix)] == [None, None]
    assert all(
        b.cvd_unavailable_reason == "anchor_prefix_not_scanned" for b in run(facts, no_prefix)
    )
    warm = run(facts, replace(no_prefix, warmup="from-anchor"))
    assert [b.cvd_base for b in warm] == [Decimal(2), Decimal(3)]
    later_anchor = run(facts, request(end=B + 3 * M, anchor=B + M))
    assert [b.cvd_base for b in later_anchor] == [None, Decimal(1), Decimal(2)]
    reset = run(facts, replace(no_prefix, resets_us=(B + 2 * M,)))
    assert [b.cvd_base for b in reset] == [None, Decimal(1)]


def test_partial_request_boundaries_asof_exact_ends_and_lag():
    partial = run(req=request(start=B + 1, end=B + 3 * M + 1))
    assert [b.bar.start_us for b in partial] == [B + M, B + 2 * M]
    assert all(b.cvd_base is None for b in partial)
    exact = run(req=request(asof=B + M))
    assert len(exact) == 1 and exact[0].bar.aggregate_event_count == 2
    assert exact[0].algorithm_available_at_us == B + M
    assert run(req=request(asof=B + M - 1)) == []
    assert run(req=request(asof=B + M, lag_us=1)) == []
    assert run(req=request(asof=B + M + 1, lag_us=1))[0].algorithm_available_at_us == B + M + 1
    assert run(req=request(start=B + 1, end=B + M)) == []


@pytest.mark.parametrize("tf", [60, 300, 900])
def test_prefix_at_cutoffs_and_future_suffix_perturbation(tf):
    full = run(req=request(tf=tf))
    for cutoff in (B, B + 1, B + M - 1, B + M, B + M + 1, B + 3 * M, B + 5 * M, B + 15 * M):
        req = request(tf=tf, asof=cutoff)
        expected = [b for b in full if b.algorithm_available_at_us <= cutoff]
        assert run(req=req) == expected
        future = [f for f in FACTS if f[0] < cutoff]
        future += [(cutoff, BIG + 100, Decimal("99999"), Decimal("0.99999999"), False)]
        assert run(future, req) == expected


@pytest.mark.parametrize("tf", [60, 300, 900])
def test_midnight_carry_epoch_alignment_and_series_isolation(tf):
    start, end = B + DAY_US - 15 * M, B + DAY_US + 15 * M
    quality = QualityPolicy(
        "midnight-v1", (QualitySpan(TimeRange(start, end), "complete", "literal-v1"),)
    )
    facts = [
        (B + DAY_US - 1, BIG, Decimal(2), Decimal("0.1"), False),
        (B + DAY_US, BIG + 1, Decimal(3), Decimal("0.2"), True),
    ]
    req = request(tf=tf, start=start, end=end, anchor=start)
    values = run(facts, req, quality)
    assert values[-1].cvd_base == Decimal("-0.10000000")
    assert len({b.segment_id for b in values}) == 1
    assert all(b.bar.start_us % req.step == 0 for b in values)
    other = list(iter_completed_bars(facts, req, quality, input_scope="another-native-series"))
    assert other[-1].cvd_base == values[-1].cvd_base
    assert other[-1].segment_id != values[-1].segment_id


@pytest.mark.parametrize("tf", [3_600, 14_400, 86_400])
def test_higher_timeframes_are_whole_epoch_aligned_utc_buckets(tf):
    """LQA-05: 1h/4h/1d aggregate the same facts; buckets start on UTC epoch multiples."""
    step = tf * 1_000_000
    quality = QualityPolicy(
        "htf-v1", (QualitySpan(TimeRange(B, B + DAY_US), "complete", "literal-v1"),)
    )
    bars = run(req=request(tf=tf, end=B + DAY_US), quality=quality)
    assert [b.bar.start_us for b in bars] == list(range(B, B + DAY_US, step))
    assert [bars[0].payload()[k] for k in ("open", "high", "low", "close")] == [
        "1.25",
        "3.125",
        "0.00000003",
        "3.125",
    ]
    assert sum(b.bar.aggregate_event_count for b in bars) == 4
    assert all(b.algorithm_available_at_us == b.bar.start_us + step for b in bars)
    # Not available before the whole bucket closes; a late fact cannot enter a closed bucket.
    assert run(req=request(tf=tf, end=B + DAY_US, asof=B + step - 1), quality=quality) == []
    late = [*FACTS, (B + step, BIG + 9, Decimal("7"), Decimal("1"), False)]
    first = run(late, request(tf=tf, end=B + DAY_US, asof=B + step), quality)
    assert [b.payload() for b in first] == [bars[0].payload()]
    with pytest.raises(ValueError, match="invalid_bar_anchor"):
        request(tf=tf, anchor=B + step // 2)


def test_checked_precision_context_overflow_and_pre2025_time_domain():
    with localcontext() as context:
        context.prec = 6
        fact = (B, BIG, Decimal("0.00000001"), Decimal("123456789012345678901.12345678"), True)
        item = run([fact], request(end=B + M))[0]
        assert item.bar.delta_base == Decimal("-123456789012345678901.12345678")
        assert Fraction(item.bar.quote_volume) == Fraction(1, 10**8) * Fraction(
            "123456789012345678901.12345678"
        )
    with pytest.raises(ValueError, match="decimal_overflow"):
        run(
            [(B, 1, Decimal("1000000000000000"), Decimal("1000000000000000"), False)],
            request(end=B + M),
        )
    req = request(start=0, end=M, asof=M, anchor=0)
    q = QualityPolicy("epoch-v1", (QualitySpan(TimeRange(0, M), "complete", "hand"),))
    assert run([(0, 1, Decimal(1), Decimal(1), False)], req, q)[0].cvd_base == 1
    assert (
        run(
            [],
            request(
                start=MAX_TIME_US - M, end=MAX_TIME_US, asof=MAX_TIME_US, anchor=MAX_TIME_US - M
            ),
            QualityPolicy("unknown-v1"),
        )[0].bar.coverage
        == "unknown"
    )


@pytest.mark.parametrize(
    "changes",
    [
        {"timeframe_s": True},
        {"timeframe_s": 120},
        {"timeframe_s": 7_200},
        {"timeframe_s": 604_800},
        {"anchor_us": B + 1},
        {"lag_us": -1},
        {"resets_us": (B + 1,)},
        {"resets_us": (B, B)},
        {"warmup": "auto"},
    ],
)
def test_invalid_requests_rejected(changes):
    with pytest.raises(ValueError):
        replace(request(), **changes)


@pytest.mark.parametrize(
    "facts",
    [
        [FACTS[1], FACTS[0]],
        [FACTS[0], FACTS[0]],
        [(B, 1, 1.1, Decimal(1), False)],
        [(B, 1, Decimal(1), Decimal("0.000000001"), False)],
        [(B, 1, Decimal("NaN"), Decimal(1), False)],
    ],
)
def test_invalid_facts_fail(facts):
    with pytest.raises((ValueError, ArithmeticError)):
        run(facts)


def _reference_add(bar, price, qty, maker):
    """Pre-LQA-02 per-fact chain, kept verbatim as the oracle for the accumulator."""
    from liqva.domain import exact_product, integer_value
    from liqva.domain.indicators import exact_sum

    buy = exact_sum((bar.buy_base, Decimal(0) if maker else qty))
    sell = exact_sum((bar.sell_base, qty if maker else Decimal(0)))
    return replace(
        bar,
        open=bar.open if bar.open is not None else price,
        close=price,
        high=max(bar.high if bar.high is not None else price, price),
        low=min(bar.low if bar.low is not None else price, price),
        buy_base=buy,
        sell_base=sell,
        volume_base=exact_sum((buy, sell)),
        delta_base=exact_sum((buy, sell.copy_negate())),
        quote_volume=exact_sum((bar.quote_volume, exact_product(price, qty)), 16),
        aggregate_event_count=integer_value(str((bar.aggregate_event_count or 0) + 1)),
    )


@pytest.mark.parametrize("seed", range(6))
@pytest.mark.parametrize("tf", [60, 3_600])
def test_accumulator_matches_reference_per_fact_chain(seed, tf):
    """LQA-02: the one-pass accumulator yields the exact bars of the old per-fact chain."""
    import random

    from liqva.domain.completed_bars import _empty

    rng = random.Random(seed)
    span = 2 * 3_600_000_000
    facts, t = [], B
    for i in range(3_000):
        t += rng.randrange(0, span // 1_500)
        price = Decimal(rng.randrange(1, 10**13)).scaleb(-rng.randrange(0, 9))
        qty = Decimal(rng.randrange(1, 10**12)).scaleb(-8)
        facts.append((t, 10**15 + i, price, qty, rng.random() < 0.5))
    end = (t // (tf * 1_000_000) + 1) * tf * 1_000_000
    quality = QualityPolicy("diff-v1", (QualitySpan(TimeRange(B, end), "complete", "diff-v1"),))
    got = [b.bar for b in run(facts, request(tf=tf, end=end), quality)]
    step, expected = tf * 1_000_000, []
    for start in range(B, end, step):
        bar = _empty(start, start + step, "complete", "")
        for fact in facts:
            if start <= fact[0] < start + step:
                bar = _reference_add(bar, *fact[2:])
        expected.append(bar)
    assert [b.payload() for b in got] == [b.payload() for b in expected]
    assert got == expected


def test_accumulator_overflow_matches_reference_chain():
    from liqva.domain.completed_bars import _empty

    big = [
        (B + i, i + 1, Decimal("9999999999"), Decimal("999999999999.99999999"), False)
        for i in range(3)
    ]
    quality = QualityPolicy("big-v1", (QualitySpan(TimeRange(B, B + M), "complete", "big-v1"),))
    with pytest.raises(ValueError, match="decimal_overflow"):
        run(big, request(end=B + M), quality)
    bar = _empty(B, B + M, "complete", "")
    with pytest.raises(ValueError, match="decimal_overflow"):
        for fact in big:
            bar = _reference_add(bar, *fact[2:])


@pytest.mark.parametrize(
    "price,qty",
    [
        (Decimal("1.500000000000"), Decimal("0.10000000")),  # product exponent < -16
        (Decimal("1.5"), Decimal("0.100000000000")),  # quantity exponent < -8
    ],
)
def test_overlong_exponents_raise_like_reference_chain(price, qty):
    """Validation accepts these values, but the old sums rejected them with decimal.Rounded."""
    from decimal import Rounded

    from liqva.domain.completed_bars import _empty

    facts = [(B + 1, 1, price, qty, False)]
    quality = QualityPolicy("long-v1", (QualitySpan(TimeRange(B, B + M), "complete", "long-v1"),))
    with pytest.raises(Rounded):
        run(facts, request(end=B + M), quality)
    with pytest.raises(Rounded):
        _reference_add(_empty(B, B + M, "complete", ""), price, qty, False)


@pytest.mark.parametrize(
    "batch",
    [
        (),
        ((),),
        ((1, Decimal("1.50000000"), True, "ab12", "ms"),),
        ((10**38 - 1, Decimal("-0.00000001"), False), (), (0,)),
        (("é",), ('a"b',), ("back\\slash",), ("tab\t",), ("del\x7f",), ("\u2028",)),
        ((Decimal("1E+3"), None, " spaced "),),
    ],
)
def test_sdk_batch_wire_bytes_equals_canonical_rows(batch):
    """LQA-02: the SDK batch byte limit keeps the exact canonical-JSON measure."""
    from liqva.sdk import batch_wire_bytes
    from liqva.storage import canonical

    assert batch_wire_bytes(batch) == sum(
        len(canonical([str(v) for v in row]).encode()) for row in batch
    )


@pytest.mark.parametrize(
    "facts",
    [
        # LQA-R2-03: base overflow and an over-long product exponent on the same fact.
        [
            (Decimal("0.00000001"), Decimal("6E29")),
            (Decimal("0.000000010000000000"), Decimal("500000000000000000000000000000")),
        ],
        [(Decimal("1"), Decimal("6E29")), (Decimal("1"), Decimal("5E29"))],
        [(Decimal("100000"), Decimal("6E16")), (Decimal("100000"), Decimal("5E16"))],
        [(Decimal("0.00000001"), Decimal("1")), (Decimal("1.000000001"), Decimal("0.00000001"))],
    ],
)
def test_combined_failures_raise_the_reference_chain_error_on_the_same_fact(facts):
    from liqva.domain.completed_bars import _Accumulator, _empty

    def outcome(step):
        try:
            for i, (price, qty) in enumerate(facts):
                step(price, qty)
        except (ValueError, ArithmeticError) as exc:
            return i, type(exc), str(exc)
        return None

    acc, ref = _Accumulator(), [_empty(B, B + M, "complete", "")]
    expected = outcome(lambda p, q: ref.append(_reference_add(ref[-1], p, q, False)))
    assert expected is not None
    assert outcome(lambda p, q: acc.add(p, q, False)) == expected
