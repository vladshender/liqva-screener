from decimal import Decimal, ROUND_UP, localcontext

from liqva.domain.study_statistics import describe_returns


def test_exact_descriptive_statistics_of_canonical_ratios():
    def summary(cohort, horizon, eligible, mean, *, censored=0, excluded=0, overlap=0):
        return {
            "cohort": cohort,
            "horizon_us": horizon,
            "anchors": eligible + censored,
            "eligible": eligible,
            "censored": censored,
            "excluded": excluded,
            "overlap_rejected": overlap,
            "mean_return": mean,
        }

    summaries = [
        summary("event", "60", 3, "0.100000000000", censored=2, excluded=1, overlap=1),
        summary("event", "120", 2, "0.000000000002"),
        summary("event", "180", 2, "-0.000000000002"),
        summary("event", "240", 2, "0.000000000000"),
        summary("control", "60", 1, "0.400000000000"),
        summary("control", "120", 0, None, censored=1),
        summary("control", "180", 0, None),
        summary("control", "240", 0, None),
    ]
    ratios = {
        ("event", 60): ["0.400000000000", "0.000000000000", "-0.100000000000"],
        ("event", 120): ["0.000000000003", "0.000000000001"],
        ("event", 180): ["-0.000000000003", "-0.000000000001"],
        ("event", 240): ["-0.000000000001", "0.000000000001"],
        ("control", 60): ["0.400000000000"],
    }
    with localcontext(prec=2, rounding=ROUND_UP):
        cells, comparisons = describe_returns(
            summaries, {key: list(map(Decimal, values)) for key, values in ratios.items()}
        )

    fields = ("minimum_return", "p25_return", "median_return", "p75_return", "maximum_return")
    assert [tuple(cell[field] for field in fields) for cell in cells] == [
        (
            "-0.100000000000",
            "-0.050000000000",
            "0.000000000000",
            "0.200000000000",
            "0.400000000000",
        ),
        ("0.000000000001", "0.000000000002", "0.000000000002", "0.000000000002", "0.000000000003"),
        (
            "-0.000000000003",
            "-0.000000000002",
            "-0.000000000002",
            "-0.000000000002",
            "-0.000000000001",
        ),
        ("-0.000000000001", "0.000000000000", "0.000000000000", "0.000000000000", "0.000000000001"),
        ("0.400000000000",) * 5,
        (None,) * 5,
        (None,) * 5,
        (None,) * 5,
    ]
    signs = ("positive", "negative", "zero")
    assert [cells[0][sign] for sign in signs] == [{"count": 1, "share": "0.333333333333"}] * 3
    assert [cells[4][sign] for sign in signs] == [
        {"count": 1, "share": "1.000000000000"},
        {"count": 0, "share": "0.000000000000"},
        {"count": 0, "share": "0.000000000000"},
    ]
    for cell, original in zip(cells, summaries, strict=True):
        assert {key: cell[key] for key in original} == original
        if cell["eligible"] == 0:
            assert [cell[sign] for sign in signs] == [{"count": 0, "share": None}] * 3
    assert comparisons == [
        {
            "horizon_us": "60",
            "event_eligible": 3,
            "control_eligible": 1,
            "mean_difference": "-0.300000000000",
        }
    ]


def test_comparison_subtracts_canonical_means_after_rounding():
    counts = {
        "horizon_us": "60",
        "anchors": 2,
        "eligible": 2,
        "censored": 0,
        "excluded": 0,
        "overlap_rejected": 0,
    }
    summaries = [
        {**counts, "cohort": "event", "mean_return": "0.000000000000"},
        {**counts, "cohort": "control", "mean_return": "0.000000000002"},
    ]
    _, comparisons = describe_returns(
        summaries,
        {
            ("event", 60): [Decimal("0.000000000000"), Decimal("0.000000000001")],
            ("control", 60): [Decimal("0.000000000001"), Decimal("0.000000000002")],
        },
    )
    assert comparisons == [
        {
            "horizon_us": "60",
            "event_eligible": 2,
            "control_eligible": 2,
            "mean_difference": "-0.000000000002",
        }
    ]
