"""Independent pinned series with shared eligibility and prefix CVD recalculation."""

from decimal import Decimal
import json
from typing import Any

from liqva.domain import Market
from liqva.domain.indicators import Bar, DAY, FIELDS, NumericDomainError, with_cvd
from liqva.services.bars import Bars, QueryControl
from liqva.storage import StorageError, canonical

MASK_VERSION = "paired-union-v1"


def raw_bar(row: dict[str, object]) -> Bar:
    values: dict[str, Any] = {}
    for field in FIELDS:
        value = row[field]
        values[field] = (
            None
            if value is None
            else int(str(value))
            if field.endswith("count")
            else Decimal(str(value))
        )
    return Bar(
        int(str(row["start_us"])),
        int(str(row["end_us"])),
        str(row["coverage"]),
        str(row["reasons"]),
        **values,
    )


def shared_bars(
    left: list[dict[str, object]], right: list[dict[str, object]], scope: str
) -> list[dict[str, object]]:
    spot, perp = [], []
    for a, b in zip(left, right, strict=True):
        if a["start_us"] != b["start_us"] or a["end_us"] != b["end_us"]:
            raise StorageError("revision_conflict")
        first, second = raw_bar(a), raw_bar(b)
        if not first.eligible or not second.eligible:
            reasons = sorted({r for bar in (first, second) for r in bar.reasons.split(",") if r})
            coverage = "excluded" if "excluded" in reasons else "unknown"
            first = second = Bar(first.start_us, first.end_us, coverage, ",".join(reasons))
        spot.append(first)
        perp.append(second)
    spot_payload, perp_payload = with_cvd(spot, scope + ":spot"), with_cvd(perp, scope + ":perp")
    result = []
    for a, b in zip(spot_payload, perp_payload, strict=True):
        x, y = a["delta_base"], b["delta_base"]
        opposite = (
            None
            if x is None or y is None
            else (
                Decimal(str(x)) != 0
                and Decimal(str(y)) != 0
                and (Decimal(str(x)) > 0) != (Decimal(str(y)) > 0)
            )
        )
        result.append(
            {
                "start_us": a["start_us"],
                "end_us": a["end_us"],
                "spot": a,
                "perp": b,
                "shared_coverage": a["coverage"],
                "opposite_delta": opposite,
            }
        )
    return result


def read_pairs(
    bars: Bars,
    spot_id: str,
    perp_id: str,
    start: int,
    end: int,
    tf: int,
    spot_revision: str | None,
    perp_revision: str | None,
    control: QueryControl | None = None,
) -> tuple[dict[str, str], list[dict[str, object]]]:
    width = tf * 1000000
    if (
        tf not in (60, 300, 900)
        or start >= end
        or start % width
        or end % width
        or (end - start) // width > 2000
    ):
        raise StorageError("invalid_parameters")
    if not bars.store.heavy.acquire(blocking=False):
        raise StorageError("capacity_busy")
    try:
        return _read_pairs(
            bars,
            spot_id,
            perp_id,
            start,
            end,
            tf,
            spot_revision,
            perp_revision,
            control or QueryControl(),
        )
    except NumericDomainError:
        raise StorageError("numeric_out_of_domain") from None
    finally:
        bars.store.heavy.release()


def _read_pairs(
    bars: Bars,
    spot_id: str,
    perp_id: str,
    start: int,
    end: int,
    tf: int,
    spot_revision: str | None,
    perp_revision: str | None,
    control: QueryControl,
) -> tuple[dict[str, str], list[dict[str, object]]]:
    control.check()
    identities = {row["id"]: json.loads(row["identity_json"]) for row in bars.store.series()}
    if spot_id not in identities or perp_id not in identities:
        raise StorageError("not_found")
    if identities[spot_id]["market"] != Market.SPOT or identities[perp_id]["market"] != Market.PERP:
        raise StorageError("invalid_parameters")
    spot = bars.store.snapshot(spot_id, spot_revision)
    perp = bars.store.snapshot(perp_id, perp_revision)
    prefix = start // DAY * DAY
    spot, left = bars._read(
        spot_id, prefix, end, tf, spot["revision_id"], control=control, calculate_cvd=False
    )
    perp, right = bars._read(
        perp_id, prefix, end, tf, perp["revision_id"], control=control, calculate_cvd=False
    )
    scope = canonical(
        [spot_id, perp_id, spot["revision_id"], perp["revision_id"], tf, MASK_VERSION, "utc_day"]
    )
    rows = shared_bars(left, right, scope)
    if control:
        control.check()
    return {
        "spot_series_id": spot_id,
        "perp_series_id": perp_id,
        "spot_revision_id": spot["revision_id"],
        "perp_revision_id": perp["revision_id"],
        "mask_version": MASK_VERSION,
    }, [r for r in rows if int(str(r["start_us"])) >= start]
