from dataclasses import replace
from pathlib import Path
import json

from liqva.domain import PERP_EXCLUSION, Span
from liqva.domain.indicators import DAY, MINUTE
from liqva.ingest import catalogue
from liqva.services.bars import Bars
from liqva.services.pairs import read_pairs
from liqva.storage import series_key
from scripts.provision_fixture import provision_chart
from tests.integration.test_api import START, END, client_at, import_first, login
from tests.integration.test_storage import changed, run, setup


def test_pairs_contract_tri_state_and_bounds(tmp_path: Path) -> None:
    with client_at(tmp_path) as client:
        headers = login(client)
        spot, perp = import_first(client, headers), import_first(client, headers, 1)
        params = {
            "spot_series_id": spot["series_id"],
            "perp_series_id": perp["series_id"],
            "spot_revision_id": spot["revision_id"],
            "perp_revision_id": perp["revision_id"],
            "from_us": START,
            "to_us": END,
            "tf": "1m",
        }
        response = client.get("/api/v1/pairs", params=params)
        assert response.status_code == 200, response.text
        body = response.json()
        assert [r["opposite_delta"] for r in body["data"][:3]] == [True, False, None]
        assert body["data"][0]["spot"]["delta_base"] == "0.30000000"
        assert body["data"][0]["perp"]["delta_base"] == "-0.20000000"
        assert body["meta"]["spot_revision_id"] == spot["revision_id"]
        assert body["meta"]["perp_revision_id"] == perp["revision_id"]
        assert body["meta"]["mask_version"] == "paired-union-v1"
        later = client.get(
            "/api/v1/pairs", params={**params, "from_us": str(int(START) + 4 * MINUTE)}
        ).json()
        assert later["data"] == body["data"][4:]
        for patch in [
            {"spot_series_id": perp["series_id"]},
            {"to_us": str(int(START) + 2001 * MINUTE)},
            {"spot_config_id": spot["series_id"]},
            {"tf": "1h"},
            {"from_us": str(int(START) + 1)},
        ]:
            assert client.get("/api/v1/pairs", params={**params, **patch}).status_code == 422


def test_paired_exclusion_masks_spot_without_changing_standalone(tmp_path: Path) -> None:
    store, sources, jobs = setup(tmp_path)
    day = PERP_EXCLUSION[0] // DAY * DAY
    try:
        ids = []
        for source in sources[:2]:
            stamp = day if source.identity.market.value == "spot" else day // 1000
            suffix = ",true" if source.identity.market.value == "spot" else ""
            new = replace(
                changed(source, f"1,100,1,100,{stamp},false{suffix}\n", day="2026-11-16"),
                complete=(Span(day, day + DAY),),
                excluded=(),
            )
            jobs.sources[new.source_file_id] = new
            result = run(jobs, new)
            assert result["state"] == "succeeded", result
            ids.append(series_key(new.identity))
        start, end = PERP_EXCLUSION[0] - MINUTE, PERP_EXCLUSION[1] + 2 * MINUTE
        _, standalone = Bars(store).read(ids[0], start, end, 60)
        meta, paired = read_pairs(Bars(store), ids[0], ids[1], start, end, 60, None, None)
        assert (
            standalone[1]["coverage"] == "complete" and standalone[1]["volume_base"] == "0.00000000"
        )
        assert paired[1]["spot"]["coverage"] == paired[1]["perp"]["coverage"] == "excluded"
        assert paired[1]["spot"]["cvd_base"] is None
        assert paired[-1]["spot"]["cvd_base"] == "0.00000000"
        assert paired[-1]["spot"]["segment_id"] != paired[0]["spot"]["segment_id"]
        assert meta["mask_version"] == "paired-union-v1"
        _, again = Bars(store).read(ids[0], start, end, 60)
        assert again == standalone
    finally:
        jobs.close()
        store.close()


def test_chart_fixtures_1440_and_shared_gap_prefix(tmp_path: Path) -> None:
    store, _, jobs = setup(tmp_path)
    try:
        provision_chart(tmp_path / "inbox")
        sources = catalogue(tmp_path / "inbox")[-2:]
        for s in sources:
            jobs.sources[s.source_file_id] = s
            assert run(jobs, s)["state"] == "succeeded"
        spot, perp = [series_key(s.identity) for s in sources]
        start = 1794960000000000
        _, rows = read_pairs(Bars(store), spot, perp, start, start + DAY, 60, None, None)
        assert len(rows) == 1440
        assert rows[720]["shared_coverage"] == "unknown"
        assert rows[1100]["shared_coverage"] == "excluded"
        assert rows[721]["spot"]["cvd_base"] == "0.00100000"
        _, viewport = read_pairs(
            Bars(store), spot, perp, start + 725 * MINUTE, start + 730 * MINUTE, 60, None, None
        )
        assert viewport == rows[725:730]
        standalone = Bars(store).read(spot, start, start + DAY, 60)[1]
        assert standalone[720]["coverage"] == "complete"
    finally:
        jobs.close()
        store.close()


def test_dev08_openapi_snapshot() -> None:
    from liqva.api import create_app

    expected = json.loads(Path("documents/07-Implementation/dev-08-openapi.json").read_text())
    actual = create_app().openapi()
    actual["paths"] = {
        path: value for path, value in actual["paths"].items() if path.startswith("/api/v1/")
    }
    actual["components"]["schemas"] = {
        name: actual["components"]["schemas"][name] for name in expected["components"]["schemas"]
    }
    assert expected == actual
