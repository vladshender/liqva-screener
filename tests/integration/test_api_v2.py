"""Offline HTTP oracle: v2 maps identities, v1 remains the fact/quality oracle."""

import hashlib
import json
from pathlib import Path
from uuid import uuid4

import pytest

from liqva.api import QueryControl
from liqva.domain.v2 import Instrument, MarketType
from liqva.ingest import catalogue
from scripts.provision_fixture import provision_chart
from tests.integration.test_api import START, END, client_at, import_first, login


def logical_store(store):
    with store.db() as db:
        tables = {
            name: [tuple(r) for r in db.execute(f"SELECT * FROM {name} ORDER BY 1")]
            for name in ("series", "dataset_revisions", "import_jobs")
        }
        schema = [tuple(r) for r in db.execute("SELECT * FROM sqlite_master ORDER BY name")]
        version = db.execute("PRAGMA user_version").fetchone()[0]
    files = {
        str(p.relative_to(store.root)): hashlib.sha256(p.read_bytes()).hexdigest()
        for p in store.root.rglob("*")
        if p.is_file() and p.name != "writer.lock" and not p.name.endswith(("-wal", "-shm"))
    }
    return tables, schema, version, files


def query(d, **extra):
    return {
        "instrument_id": d["instrument_id"],
        "revision_id": d["legacy"]["revision_id"],
        "from_us": START,
        "to_us": END,
        **extra,
    }


def test_catalog_is_not_phantom_data(tmp_path: Path):
    with client_at(tmp_path) as c:
        assert c.get("/api/v2/instruments").status_code == 401
        login(c)
        catalog = c.get("/api/v2/instruments").json()["data"]
        assert len(catalog) == 13
        crypto = [e for e in catalog if e["instrument"]["asset_class"] == "crypto"]
        assert {(e["instrument"]["symbol"], e["instrument"]["market"]) for e in crypto} == {
            (s, m) for s in ("BTCUSDT", "ETHUSDT", "SOLUSDT") for m in ("spot", "usd_m_perpetual")
        }
        for e in catalog:
            assert e["qualification"] == "type_catalog_only"
            assert e["from_us"] == "0"
            if e["instrument"]["market"] == "forex":
                assert e["event_kinds"] == ["quote"] and e["capabilities"] == ["bid_ask_quotes"]
            assert (
                c.get("/api/v2/datasets", params={"instrument_id": e["instrument_id"]}).json()[
                    "data"
                ]
                == []
            )
        assert c.get("/api/v2/instruments?path=secret").status_code == 422


def test_exact_equivalence_pins_and_no_mutation(tmp_path: Path):
    with client_at(tmp_path) as c:
        headers = login(c)
        old = import_first(c, headers)
        # Second date advances active; the first UUID must remain addressable.
        provision_chart(tmp_path / "inbox")
        c.app.state.sources = catalogue(tmp_path / "inbox")
        c.app.state.jobs.sources = {s.source_file_id: s for s in c.app.state.sources}
        import_first(c, headers, 3)
        store = c.app.state.store
        before = logical_store(store)
        source_hashes = {
            p.name: hashlib.sha256(p.read_bytes()).hexdigest()
            for p in (tmp_path / "inbox").iterdir()
            if p.is_file()
        }
        listing = c.get("/api/v2/datasets").json()["data"]
        d = next(r for r in listing if r["legacy"]["series_id"] == old["series_id"])
        active_revision = d["legacy"]["revision_id"]
        assert active_revision != old["revision_id"]
        route = f"/api/v2/datasets/{d['series_id']}"
        pinned = c.get(
            route + f"/revisions/{old['revision_id']}", params={"instrument_id": d["instrument_id"]}
        )
        assert pinned.status_code == 200, pinned.text
        d = pinned.json()["data"]
        assert d["legacy"] == {"series_id": old["series_id"], "revision_id": old["revision_id"]}
        assert d["identity"]["numeric_profile"] == {
            "id": "decimal38-8-8-v1",
            "price_scale": "8",
            "qty_scale": "8",
            "precision": "38",
        }
        assert (
            d["query_bounds"]["from_us"] == "1735689600000000"
            and d["data_bounds"]["from_us"] == START
        )
        v1 = c.get(
            f"/api/v1/series/{old['series_id']}/bars",
            params={"from_us": START, "to_us": END, "revision_id": old["revision_id"]},
        ).json()
        v2 = c.get(route + "/bars", params=query(d))
        assert v2.status_code == 200, v2.text
        assert v2.json()["data"] == v1["data"]
        assert v2.json()["data"][0]["volume_base"] == "0.70000000"
        assert v2.json()["data"][2]["volume_base"] is None
        assert v2.json()["meta"]["quality_summary"] == {
            k: str(v) for k, v in v1["meta"]["quality_summary"].items()
        }
        assert v2.json()["meta"]["dataset"] == d
        first = c.get(route + "/bars", params=query(d, limit="2")).json()
        second = c.get(
            route + "/bars", params=query(d, limit="2", cursor=first["meta"]["next_cursor"])
        ).json()
        assert (
            first["data"]
            + second["data"]
            + c.get(
                route + "/bars", params=query(d, limit="2", cursor=second["meta"]["next_cursor"])
            ).json()["data"]
            == v1["data"]
        )
        assert logical_store(store) == before
        assert source_hashes == {
            p.name: hashlib.sha256(p.read_bytes()).hexdigest()
            for p in (tmp_path / "inbox").iterdir()
            if p.is_file()
        }
        evidence = tmp_path / "equivalence.json"
        evidence.write_text(
            json.dumps(
                {
                    "legacy": d["legacy"],
                    "v2": d["series_id"],
                    "fact_rows": len(v1["data"]),
                    "immutable_files": len(before[3]),
                    "source_files": source_hashes,
                    "store_file_sha256_before_and_after": before[3],
                    "schema_version": before[2],
                    "schema_sha256_before_and_after": hashlib.sha256(
                        json.dumps(before[1]).encode()
                    ).hexdigest(),
                    "tables_sha256_before_and_after": hashlib.sha256(
                        json.dumps(before[0]).encode()
                    ).hexdigest(),
                    "active_revision": active_revision,
                    "v1_v2_quality_and_exact_facts_equal": True,
                    "no_mutation": True,
                }
            ),
            encoding="utf-8",
        )


def test_rejects_identity_revision_bounds_security_and_busy(tmp_path: Path):
    with client_at(tmp_path) as c:
        headers = login(c)
        import_first(c, headers)
        d = c.get("/api/v2/datasets").json()["data"][0]
        route = f"/api/v2/datasets/{d['series_id']}/bars"
        for change, status in [
            ({"instrument_id": Instrument.crypto("ETHUSDT", MarketType.SPOT).id}, 422),
            ({"instrument_id": Instrument.forex("EURUSD").id}, 422),
            ({"revision_id": str(uuid4())}, 410),
            ({"revision_id": "s2_" + "a" * 64}, 422),
            ({"from_us": "0"}, 422),
            ({"to_us": "4102444800000001"}, 422),
            ({"source_profile": "synthetic_fixture"}, 422),
            ({"feed": "agg"}, 422),
            ({"limit": "5001"}, 422),
            ({"to_us": str(int(START) + 32 * 86400000000)}, 422),
        ]:
            response = c.get(route, params=query(d, **change))
            assert response.status_code == status, (change, response.text)
        assert (
            c.get(
                route, params=list(query(d).items()) + [("revision_id", d["legacy"]["revision_id"])]
            ).status_code
            == 422
        )
        assert (
            c.get(
                route.replace(d["series_id"], d["legacy"]["series_id"]), params=query(d)
            ).status_code
            == 422
        )
        for h in (
            {"Host": "localhost:8765"},
            {"Origin": "https://evil.test"},
            {"Sec-Fetch-Site": "cross-site"},
        ):
            assert c.get(route, params=query(d), headers=h).status_code == 403
        store = c.app.state.store
        store.heavy.acquire()
        try:
            response = c.get(route, params=query(d))
            assert response.status_code == 429 and response.headers["retry-after"] == "1"
        finally:
            store.heavy.release()
        with store.db() as db:
            db.execute(
                "UPDATE dataset_revisions SET available=0 WHERE id=?", (d["legacy"]["revision_id"],)
            )
        unavailable = c.get("/api/v2/datasets").json()["data"][0]
        assert (
            unavailable["capabilities"] == []
            and unavailable["qualification"]["reason"] == "revision_unavailable"
        )
        assert c.get(route, params=query(d)).status_code == 410


def test_pairs_equivalence_and_feed_gate(tmp_path: Path):
    with client_at(tmp_path) as c:
        h = login(c)
        for i in (0, 1, 2):
            import_first(c, h, i)
        ds = c.get("/api/v2/datasets").json()["data"]
        spot = next(d for d in ds if d["identity"]["instrument"]["market"] == "spot")
        perp = next(
            d
            for d in ds
            if d["identity"]["instrument"]["market"] == "usd_m_perpetual"
            and d["identity"]["feed"] == "raw"
        )
        p = {
            "spot_series_id": spot["series_id"],
            "perp_series_id": perp["series_id"],
            "spot_instrument_id": spot["instrument_id"],
            "perp_instrument_id": perp["instrument_id"],
            "spot_revision_id": spot["legacy"]["revision_id"],
            "perp_revision_id": perp["legacy"]["revision_id"],
            "from_us": START,
            "to_us": END,
        }
        a = c.get("/api/v2/pairs", params=p)
        assert a.status_code == 200, a.text
        b = c.get(
            "/api/v1/pairs",
            params={
                k: v
                for k, v in {
                    **p,
                    "spot_series_id": spot["legacy"]["series_id"],
                    "perp_series_id": perp["legacy"]["series_id"],
                }.items()
                if not k.endswith("instrument_id")
            },
        )
        assert a.json()["data"] == b.json()["data"]
        for d, expected in ((spot, "unknown"), (perp, "excluded")):
            result = c.get(
                f"/api/v2/datasets/{d['series_id']}/bars",
                params=query(d, from_us="1794840600000000", to_us="1794840660000000"),
            ).json()["data"][0]
            assert result["quality"]["coverage"] == expected
            assert result["volume_base"] is None and result["cvd_base"] is None
        agg = next(d for d in ds if d["identity"]["feed"] == "agg")
        assert (
            c.get(
                "/api/v2/pairs",
                params={
                    **p,
                    "perp_series_id": agg["series_id"],
                    "perp_revision_id": agg["legacy"]["revision_id"],
                },
            ).status_code
            == 422
        )


def test_v2_passes_deadline_control_and_releases_native_slot(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
):
    with client_at(tmp_path) as c:
        import_first(c, login(c))
        d = c.get("/api/v2/datasets").json()["data"][0]

        class Expired(QueryControl):
            def __init__(self):
                super().__init__()
                self.deadline = 0

        monkeypatch.setattr("liqva.api.QueryControl", Expired)
        response = c.get(f"/api/v2/datasets/{d['series_id']}/bars", params=query(d))
        assert response.status_code == 409 and response.json()["error"]["code"] == "query_cancelled"
        assert c.app.state.store.heavy.acquire(blocking=False)
        c.app.state.store.heavy.release()
