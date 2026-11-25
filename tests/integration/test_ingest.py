from dataclasses import replace
import json
from pathlib import Path
import zipfile

import pytest

from liqva.domain import Feed, Identity, Market, Profile
from liqva.ingest import catalogue, contained_open, parse_row, zip_trades
from scripts.provision_fixture import provision


def test_catalogue_canonical_and_provenance(tmp_path: Path) -> None:
    provision(tmp_path)
    sources = catalogue(tmp_path)
    assert len(sources) == 3
    assert len({source.source_file_id for source in sources}) == 3
    assert [len(list(source.trades())) for source in sources] == [7, 2, 1]
    spot, perp, agg = sources
    assert list(spot.trades())[0][1].event_id == 9007199254740993
    assert list(perp.trades())[0][1].original_precision == "ms"
    assert list(agg.trades())[0][1].first_trade_id == 9007199254740993
    assert len(spot.complete) == 2
    assert spot.schema_id == "spot-raw-v1"
    assert not any(span.contains(1794873720000000) for span in spot.complete)
    assert catalogue(tmp_path) == sources
    with pytest.raises(ValueError, match="source_changed"):
        list(replace(spot, sha256="0" * 64).trades())
    path = tmp_path / "source_spot_raw.json"
    qualification = json.loads(path.read_text())
    qualification["source_sha256"] = "0" * 64
    path.write_text(json.dumps(qualification))
    with pytest.raises(ValueError, match="qualification_mismatch"):
        catalogue(tmp_path)


@pytest.mark.parametrize(
    "member",
    ["../trade.csv", "/trade.csv", "a/trade.csv", "a\\trade.csv", "C:trade.csv", "trade.txt"],
)
def test_zip_path_guards(tmp_path: Path, member: str) -> None:
    path = tmp_path / "bad.zip"
    with zipfile.ZipFile(path, "w") as archive:
        archive.writestr(member, "bad")
    with path.open("rb") as handle, pytest.raises(ValueError, match="unsafe_zip_member"):
        list(zip_trades(handle, Identity(Market.SPOT, Feed.RAW, Profile.FIXTURE), "2026-11-17"))


def test_zip_bomb_corruption_line_limit_and_links(tmp_path: Path) -> None:
    identity = Identity(Market.SPOT, Feed.RAW, Profile.FIXTURE)
    path = tmp_path / "bad.zip"
    with zipfile.ZipFile(path, "w", compression=zipfile.ZIP_DEFLATED) as archive:
        archive.writestr("trade.csv", b"0" * 100000)
    with path.open("rb") as handle, pytest.raises(ValueError, match="zip_expansion_limit"):
        list(zip_trades(handle, identity, "2026-11-17"))
    with zipfile.ZipFile(path, "w") as archive:
        info = zipfile.ZipInfo("trade.csv")
        info.create_system = 3
        info.external_attr = 0o120777 << 16
        archive.writestr(info, "target")
    with path.open("rb") as handle, pytest.raises(ValueError, match="unsafe_zip_member"):
        list(zip_trades(handle, identity, "2026-11-17"))
    with zipfile.ZipFile(path, "w") as archive:
        archive.writestr("trade.csv", "0" * 65537)
    with path.open("rb") as handle, pytest.raises(ValueError, match="decompressed_byte_limit"):
        list(zip_trades(handle, identity, "2026-11-17"))
    path.write_bytes(b"not a zip")
    with path.open("rb") as handle, pytest.raises(zipfile.BadZipFile):
        list(zip_trades(handle, identity, "2026-11-17"))
    for relative in ("../bad.zip", "/bad.zip", "x:bad.zip"):
        with pytest.raises(ValueError):
            with contained_open(tmp_path, relative):
                pass


def test_schema_flags_date_and_scale() -> None:
    identity = Identity(Market.SPOT, Feed.RAW, Profile.FIXTURE)
    valid = ["1", "100", "0.1", "10", "1794873600000000", "false", "true"]
    assert parse_row(valid, identity, "2026-11-17").side == "buy"
    archived = valid.copy()
    archived[5:7] = ["False", "True"]
    assert (
        parse_row(archived, replace(identity, profile=Profile.ARCHIVE), "2026-11-17").side == "buy"
    )
    for index, bad in [(1, "0"), (2, "0.000000001"), (4, "1794787200000000"), (5, "False")]:
        row = valid.copy()
        row[index] = bad
        with pytest.raises((ValueError, ArithmeticError)):
            parse_row(row, identity, "2026-11-17")
    with pytest.raises(ValueError, match="unsupported_schema"):
        parse_row(valid[:-1], identity, "2026-11-17")
