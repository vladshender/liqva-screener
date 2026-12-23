"""The list of years in a request: which lists are a request at all and what one year of it is."""

import pytest

from liqva.domain.v2 import TimeRange
from liqva.hypothesis_run import DAY, HypothesisRequest, year_range
from liqva.study_worker import encoded
from tests.unit.test_fx_m1 import MIN, us

REF = {
    "series_family": "fx-m1-bid-v1",
    "series_id": "s2_" + "0" * 64,
    "revision_id": "10000000-0000-4000-8000-000000000000",
    "manifest_sha256": "0" * 64,
    "direction": "long",
    "zone_tf_s": 3600,
    "setup": "swing-sweep-reclaim-v1",
}


def asked(chosen, **changes):
    first, last = chosen[0], chosen[-1]
    edges = {"start_us": str(us(first, 1, 1)), "end_us": str(us(last, 12, 31, 22))}
    return {**REF, **edges, "years": chosen, **changes}


def test_a_year_is_a_calendar_year_up_to_the_last_close():
    assert year_range(2023) == TimeRange(us(2023, 1, 1), us(2023, 12, 31, 22))
    leap = year_range(2024)
    assert leap == TimeRange(us(2024, 1, 1), us(2024, 12, 31, 22))
    assert leap.end_us - leap.start_us == 366 * DAY - 120 * MIN
    req = HypothesisRequest.model_validate(asked([2000, 2024]))
    part = req.of_year(2024)
    assert (part.start_us, part.end_us) == (str(leap.start_us), str(leap.end_us))
    assert part == HypothesisRequest.model_validate({**asked([2024]), "years": None})
    assert "years" not in part.model_dump()


def test_years_are_part_of_the_request_and_absent_from_all_others():
    whole = HypothesisRequest.model_validate(asked([2019, 2021]))
    wire = encoded(whole.model_dump())
    assert b'"years":[2019,2021]' in wire
    assert HypothesisRequest.model_validate_json(wire) == whole
    # The same edges with another year inside are another request.
    assert wire != encoded(HypothesisRequest.model_validate(asked([2019, 2020, 2021])).model_dump())
    assert HypothesisRequest.model_validate(asked(list(range(1990, 2020)))).years
    single = {**asked([2021]), "years": None}
    assert b"years" not in encoded(HypothesisRequest.model_validate(single).model_dump())


@pytest.mark.parametrize(
    "reason,values",
    [
        ("at least 1 item", asked([2021], years=[])),
        ("at most 30 items", asked(list(range(1990, 2021)))),
        ("study_years", asked([2021, 2021])),
        ("study_years", asked([2020, 2021], years=[2021, 2020])),
        ("study_years", asked([2019, 2022, 2021])),
        ("greater than or equal", asked([1969])),
        ("less than or equal", asked([2100])),
        ("valid integer", asked([2021], years=["2021"])),
        ("valid integer", asked([2021], years=[2021.0])),
        ("valid integer", asked([2021], years=[True])),
        ("valid list", asked([2021], years=2021)),
        ("valid list", asked([2021], years={})),
        ("study_bounds", asked([2021], start_us=str(us(2021, 1, 1, 1)))),
        ("study_bounds", asked([2021], end_us=str(us(2022, 1, 1)))),
        ("study_bounds", asked([2020, 2021], end_us=str(us(2020, 12, 31, 22)))),
        ("study_bounds", asked([2020, 2021], start_us=str(us(2021, 1, 1)))),
        ("study_bounds", asked([2025], final_of="10000000-0000-4000-8000-000000000001")),
        ("study_bounds", asked([2026], final_of="10000000-0000-4000-8000-000000000001")),
        # Without the list the period still ends within a year.
        ("study_bounds", {**asked([2020, 2021]), "years": None}),
    ],
)
def test_wrong_years_are_not_a_request(reason, values):
    with pytest.raises(ValueError, match=reason):
        HypothesisRequest.model_validate(values)
