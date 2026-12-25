"""Digests of long-life runs recorded from main at 418cb28, before setups of a day and longer."""

import hashlib

import pytest

from liqva import fx_study, hypothesis_run
from liqva.domain.v2 import TimeRange
from liqva.hypothesis_run import compute
from liqva.hypothesis_years import compute_years
from liqva.study_worker import encoded
from tests.integration.long_market import END, FVG, SWEEP, request, store, two_files
from tests.unit.test_fx_m1 import us

YEARS = {
    2023: TimeRange(us(2024, 12, 9), us(2024, 12, 14)),
    2024: TimeRange(us(2024, 12, 18, 8), us(2024, 12, 31, 22)),
    2025: TimeRange(us(2025, 1, 1), END),
}
NARROW = {"swing_left": 1, "swing_right": 1}
# The first wait is named differently by the two setups.
PATIENT = {FVG: {"return_bars": 200}, SWEEP: {"sweep_bars": 200}}
# Setup and entry timeframes, a period, a side and what differs from the usual parameters.
RUNS = {
    "1m-1m": (60, 60, us(2025, 1, 8), us(2025, 1, 10), "long", {}),
    "15m-5m": (900, 300, us(2024, 12, 20), us(2025, 1, 8), "short", NARROW),
    "1h-1m": (3600, 60, us(2024, 12, 23), us(2025, 1, 4), "short", {}),
    "1h-5m": (3600, 300, us(2024, 12, 18, 8), us(2025, 1, 17), "long", {}),
    "4h-15m": (14400, 900, us(2024, 12, 18, 8), END, "short", NARROW),
    "8h-1h": (28800, 3600, us(2024, 12, 18, 8), END, "long", NARROW),
}
MANY = {
    "years-1h-5m": (3600, 300, "long"),
    "years-8h-15m": (28800, 900, "short"),
}
# spec_id, request, result.json, events of the run or of every year in turn
GOLDEN = {
    ("15m-5m", FVG): [
        "fdf574d9db0b71c60241",
        "c5952724f393ec3b178c",
        "20249a1ba048f541ed35",
        "dceefc55c52f6cf6cb5f",
    ],
    ("15m-5m", SWEEP): [
        "586c90de8cf0cab6c928",
        "1d8937c204a7efa3bf54",
        "18efc86c8456b6449913",
        "27708aeb12ca718f8ebd",
    ],
    ("1h-1m", FVG): [
        "4fdfff1270723b215090",
        "fc9032fdeeda0a9e2fa7",
        "57e7c7359f11ecaceda6",
        "aec2f8a12e2f9c7b4338",
    ],
    ("1h-1m", SWEEP): [
        "3ee56f7e769a242d0a61",
        "ed860cc3e1d4ee94b396",
        "67842ef4b15c6b2f42cb",
        "4e6561c171c45d7f9036",
    ],
    ("1h-5m", FVG): [
        "324e23994aed46291f76",
        "fe5ffd86294461c6b2f0",
        "937a2d25d94c8bb55c0d",
        "95e152cd8994b57217de",
    ],
    ("1h-5m", SWEEP): [
        "002397916d1a76bb5b26",
        "dfe3a2e6a1fad355d645",
        "0f00a30febd26e82c264",
        "3db9dabe6b7d0d43ba2d",
    ],
    ("1m-1m", FVG): [
        "4d8c7e809a3b16c0b820",
        "e767e385db4b42857688",
        "f32e993918134ef50765",
        "52b55802add792fab094",
    ],
    ("1m-1m", SWEEP): [
        "e7bc54ab8011b7a3093e",
        "a64f5879bc46a222fa30",
        "40375dbe049d1e08b71a",
        "7f597ea933cff3b12c31",
    ],
    ("4h-15m", FVG): [
        "76c8c57fcc1e9766f892",
        "25c532ec3fd81f571e2f",
        "f480bd4db458848f7e0f",
        "75a879ef0737f739c7fd",
    ],
    ("4h-15m", SWEEP): [
        "63386ad49c6302c00490",
        "c640c8895c5f7ab1741c",
        "c3ff3552fd3933585538",
        "a13765f55b82aaba0130",
    ],
    ("8h-1h", FVG): [
        "9c588b9f4568facd29b9",
        "60239de9ef6bc4d69313",
        "90762c41892b9a5915d7",
        "db45bbab3fcd9e722757",
    ],
    ("8h-1h", SWEEP): [
        "d70339980f3ce8676231",
        "0930ac45ddca152c5157",
        "933bac4ea7a9e01bc33e",
        "9e312eae66b9299d7abb",
    ],
    ("years-1h-5m", FVG): [
        "c2918c37da5b0e2c91e5",
        "f75b4c04a14cc36cba1e",
        "7b281f56b2b5073d8af2",
        "ee06ef11a9777d6d7897",
    ],
    ("years-1h-5m", SWEEP): [
        "b7a939e2f8697b0a398a",
        "6923514010881376a310",
        "f300469ef7e36d8664ce",
        "410bd2fe4c979fb4838e",
    ],
    ("years-8h-15m", FVG): [
        "afb66f368012ba15342e",
        "40866048d2ebc4b7245c",
        "e0402f9e882f03996505",
        "7c18d708e159f3e470af",
    ],
    ("years-8h-15m", SWEEP): [
        "cd9913ca11b801714859",
        "00a825fc72d455a3ccf1",
        "48cba996d46ffaae2e51",
        "44095869c6154ffba5dd",
    ],
}


@pytest.fixture(scope="module")
def market(tmp_path_factory):
    return store(tmp_path_factory.mktemp("golden"), *two_files())


def digests(req, directory):
    files = [
        encoded(req.model_dump()),
        *((directory / name).read_bytes() for name in ("result.json", *events(directory))),
    ]
    found = hashlib.sha256(files[0]), hashlib.sha256(files[1]), hashlib.sha256(b"".join(files[2:]))
    return [req.spec().spec_id[-20:], *(h.hexdigest()[:20] for h in found)]


def events(directory):
    return sorted(path.name for path in directory.glob("events*"))


@pytest.mark.parametrize("setup", [FVG, SWEEP])
@pytest.mark.parametrize("name", RUNS)
def test_a_run_of_an_earlier_pair_keeps_its_bytes(market, tmp_path, monkeypatch, name, setup):
    monkeypatch.setattr(fx_study, "MIN_COVERAGE", 50)  # Long gaps spoil candles of eight hours.
    zone, entry, start, end, direction, parameters = RUNS[name]
    rules = {"setup": setup, "direction": direction, "parameters": parameters}
    req = request(market, zone, entry, start, end, **rules)
    detail = compute(market, req, tmp_path)
    assert detail["summary"]["candidates"] > 0
    assert digests(req, tmp_path) == GOLDEN[name, setup]


@pytest.mark.parametrize("setup", [FVG, SWEEP])
@pytest.mark.parametrize("name", MANY)
def test_several_years_of_an_earlier_pair_keep_their_bytes(
    market, tmp_path, monkeypatch, name, setup
):
    monkeypatch.setattr(hypothesis_run, "year_range", YEARS.__getitem__)
    monkeypatch.setattr(fx_study, "MIN_COVERAGE", 50)
    zone, entry, direction = MANY[name]
    rules = {"setup": setup, "direction": direction, "parameters": {**NARROW, **PATIENT[setup]}}
    edges = YEARS[2023].start_us, YEARS[2025].end_us
    req = request(market, zone, entry, *edges, years=list(YEARS), **rules)
    detail = compute_years(market, req, tmp_path)
    assert detail["summary"]["candidates"] > 0
    assert digests(req, tmp_path) == GOLDEN[name, setup]
