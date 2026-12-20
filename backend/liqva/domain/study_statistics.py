"""Descriptive statistics over eligible canonical return ratios from a verified scan."""

from decimal import Context, Decimal, ROUND_HALF_EVEN, localcontext
from typing import Any

from liqva.domain.event_study import Cohort
from liqva.domain.path_outcome import rounded as _rounded


def _quartile(sorted_ratios: list[Decimal], quarter: int) -> Decimal:
    index, remainder = divmod((len(sorted_ratios) - 1) * quarter, 4)
    lower = sorted_ratios[index]
    if remainder == 0:
        return lower
    return _rounded(lower + (sorted_ratios[index + 1] - lower) * remainder / 4)


def _distribution(ratios: list[Decimal]) -> dict[str, object]:
    ratios.sort()
    size = len(ratios)
    positive = sum(ratio > 0 for ratio in ratios)
    negative = sum(ratio < 0 for ratio in ratios)
    signs = {
        sign: {
            "count": count,
            "share": format(_rounded(Decimal(count) / size), "f") if size else None,
        }
        for sign, count in (
            ("positive", positive),
            ("negative", negative),
            ("zero", size - positive - negative),
        )
    }
    return {
        **signs,
        "minimum_return": format(ratios[0], "f") if size else None,
        "p25_return": format(_quartile(ratios, 1), "f") if size else None,
        "median_return": format(_quartile(ratios, 2), "f") if size else None,
        "p75_return": format(_quartile(ratios, 3), "f") if size else None,
        "maximum_return": format(ratios[-1], "f") if size else None,
    }


def describe_returns(
    summaries: list[dict[str, Any]], ratios: dict[tuple[Cohort, int], list[Decimal]]
) -> tuple[list[dict[str, object]], list[dict[str, object]]]:
    cells: list[dict[str, object]] = []
    comparisons: list[dict[str, object]] = []
    by_key = {(s["cohort"], s["horizon_us"]): s for s in summaries}
    with localcontext(Context(prec=100, rounding=ROUND_HALF_EVEN)):
        for summary in summaries:
            cohort, horizon = summary["cohort"], summary["horizon_us"]
            values = ratios.get((cohort, int(horizon)), [])
            cells.append(
                {
                    **{
                        key: summary[key]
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
                    },
                    **_distribution(values),
                }
            )
            if cohort == "event":
                control = by_key["control", horizon]
                if summary["eligible"] and control["eligible"]:
                    difference = Decimal(summary["mean_return"]) - Decimal(control["mean_return"])
                    comparisons.append(
                        {
                            "horizon_us": horizon,
                            "event_eligible": summary["eligible"],
                            "control_eligible": control["eligible"],
                            "mean_difference": format(_rounded(difference), "f"),
                        }
                    )
    return cells, comparisons
