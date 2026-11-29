"""Isolated native HTTP metadata, exact manifests and bounded publication oracles."""

from concurrent.futures import ThreadPoolExecutor
from contextlib import closing, contextmanager
import hashlib
import json
from pathlib import Path
import sqlite3
from threading import Event
from uuid import uuid4

from fastapi.testclient import TestClient
import pytest

from liqva.api import ORIGIN, create_app
from liqva.crypto_ingest import ingest
from liqva.dataset_pins import create_owned, metadata
from liqva.domain.v2 import Instrument, MarketType
from liqva.native_metadata import Reader
from liqva.storage import canonical
from tests.integration.test_api import TOKEN, login
from tests.integration.test_crypto_ingest import row, source
from tests.integration.test_dataset_pins import seeded

BASE = "/api/v2/native"


@contextmanager
def client(tmp: Path, root: Path | None):
    app = create_app(tmp / "owner", [], TOKEN, native_metadata_root=root)
    with TestClient(app, base_url=ORIGIN) as c:
        login(c)
        yield c


def logical(root: Path):
    with metadata(root) as db:
        schema = db.execute("SELECT * FROM sqlite_master ORDER BY name").fetchall()
        tables = {
            name: db.execute(f"SELECT * FROM {name} ORDER BY 1").fetchall()
            for name in ("series", "revisions", "jobs", "dataset_pins", "dataset_pin_schema")
        }
        version = db.execute("PRAGMA user_version").fetchone()
    return schema, tables, version


def bytes_at(root: Path):
    return {
        str(p.relative_to(root)): hashlib.sha256(p.read_bytes()).hexdigest()
        for p in root.rglob("*")
        if p.is_file()
        and p.name != "writer.lock"
        and not p.name.endswith(("-wal", "-shm", "-journal"))
    }


def replace_manifest(root, revision, change):
    # Explicit close: sqlite3's transaction context alone leaves a live writer.
    with closing(sqlite3.connect(root / "crypto-v2.sqlite3")) as db, db:
        manifest = json.loads(
            db.execute("SELECT manifest FROM revisions WHERE id=?", (revision,)).fetchone()[0]
        )
        change(manifest)
        wire = canonical(manifest)
        db.execute(
            "UPDATE revisions SET manifest=?,sha256=? WHERE id=?",
            (wire, hashlib.sha256(wire.encode()).hexdigest(), revision),
        )


def test_six_identities_exact_profiles_old_pin_readonly_and_legacy_isolation(tmp_path, monkeypatch):
    root = tmp_path / "v2"
    expected = {}
    for symbol in ("BTCUSDT", "ETHUSDT", "SOLUSDT"):
        for market in (MarketType.SPOT, MarketType.PERP):
            item = source(
                tmp_path,
                [row(market=market)],
                symbol=symbol,
                market=market,
                name=symbol + market,
            )
            revision = ingest(item, root)["revision_id"]
            expected[item.series.id] = (item.series.payload(), revision)
    series = item.series.id
    old = expected[series][1]
    pin = create_owned(root, series, old)
    new = ingest(
        source(
            tmp_path,
            [row("2025-01-02", market=market, event_id="2")],
            symbol=symbol,
            market=market,
            period="2025-01-02",
            name="new-day",
        ),
        root,
    )["revision_id"]

    def forbidden(*args, **kwargs):
        pytest.fail("metadata access started writer/sync/download/native scan")

    monkeypatch.setattr("liqva.historical_sync.AppSync.start", forbidden)
    before = logical(root), bytes_at(root), bytes_at(tmp_path / "inbox")
    with client(tmp_path, root) as c:
        # Store bootstrap is finished before forbidding native/write helpers.
        monkeypatch.setattr("duckdb.connect", forbidden)
        monkeypatch.setattr("liqva.crypto_ingest.connect", forbidden)
        monkeypatch.setattr("liqva.dataset_pins.verify", forbidden)
        assert not hasattr(c.app.state, "historical_sync")
        assert c.get(BASE + "/status").json()["data"]["state"] == "metadata_readable"
        assert c.get("/api/v2/datasets").json()["data"] == []
        assert c.get("/api/v1/series").json()["data"] == []
        first = c.get(BASE + "/datasets?limit=2").json()
        items = first["data"]["items"]
        after = first["data"]["next_after"]
        while after:
            page = c.get(BASE + "/datasets", params={"limit": 2, "after": after}).json()
            items += page["data"]["items"]
            after = page["data"]["next_after"]
        assert len(items) == 6
        assert [d["manifest"]["series_id"] for d in items] == sorted(expected)
        assert first["meta"]["contract_version"] == "native-metadata-v1"
        for data in items:
            manifest = data["manifest"]
            identity, revision = expected[manifest["series_id"]]
            assert manifest["identity"] == identity
            instrument = identity["instrument"]
            assert (
                data["instrument_id"]
                == Instrument.crypto(instrument["symbol"], MarketType(instrument["market"])).id
            )
            assert identity["source_profile_version"] == "binance-agg-archive-v1"
            assert identity["instrument_spec_version"] == "unqualified-spec-v1"
            assert identity["normalizer_version"] == "v2"
            assert identity["numeric_profile"] == {
                "id": "decimal38-8-8-v1",
                "price_scale": "8",
                "qty_scale": "8",
                "precision": "38",
            }
            assert identity["time_profile"] == (
                "binance-spot-date-unit-v1"
                if instrument["market"] == "spot"
                else "binance-perp-epoch-ms-v1"
            )
            assert manifest["revision_id"] == (new if manifest["series_id"] == series else revision)
            assert manifest["partitions"]["2025-01-01"]["rows"] == "1"
            assert data["availability"] == {
                "metadata": "readable",
                "manifest_file": "matches_metadata",
                "artifacts": "not_checked",
                "integrity": "not_checked",
                "rerun": "unknown",
            }
            assert data["capabilities"] == []
        pinned = c.get(BASE + "/pins/" + pin["pin_id"])
        assert pinned.status_code == 200, pinned.text
        assert pinned.json()["data"]["pin"] == pin
        dataset = pinned.json()["data"]["dataset"]
        assert dataset["manifest"]["revision_id"] == old != new
        assert list(dataset["manifest"]["partitions"]) == ["2025-01-01"]
        assert c.get(BASE + f"/datasets/{series}/revisions/{old}").json()["data"] == dataset
        assert c.get(BASE + "/pins").json()["data"] == {"items": [pin], "next_after": None}
        assert c.get(BASE + "/pins", params={"after": pin["pin_id"]}).json()["data"]["items"] == []
    assert (logical(root), bytes_at(root), bytes_at(tmp_path / "inbox")) == before


@pytest.mark.parametrize(
    "kind", ["unconfigured", "missing", "unmarked", "corrupt", "version", "schema"]
)
def test_explicit_store_states_no_initialization(tmp_path, kind):
    root = None if kind == "unconfigured" else tmp_path / "v2"
    if kind not in ("unconfigured", "missing"):
        if kind == "unmarked":
            root.mkdir()
        else:
            root, _, _, _ = seeded(tmp_path)
            if kind == "corrupt":
                (root / "crypto-v2.sqlite3").write_bytes(b"not SQLite")
            else:
                with closing(sqlite3.connect(root / "crypto-v2.sqlite3")) as db, db:
                    db.execute(
                        "PRAGMA user_version=99" if kind == "version" else "DROP TABLE series"
                    )
    before = bytes_at(root) if root and root.exists() else {}
    with client(tmp_path, root) as c:
        state = c.get(BASE + "/status").json()["data"]["state"]
        assert state == (
            "unavailable"
            if kind in ("missing", "unmarked")
            else "unconfigured"
            if root is None
            else "corrupt"
        )
        response = c.get(BASE + "/datasets")
        assert response.status_code == (503 if state in ("unavailable", "unconfigured") else 409)
        assert str(tmp_path) not in response.text
    assert (bytes_at(root) if root and root.exists() else {}) == before
    if kind == "missing":
        assert not root.exists()


@pytest.mark.parametrize("target", ["revision", "manifest-file", "manifest-hash", "manifest-shape"])
def test_pinned_missing_or_corrupt_is_error_never_latest(tmp_path, target):
    root, series, old, pin = seeded(tmp_path)
    new = ingest(
        source(tmp_path, [row("2025-01-02", event_id="2")], period="2025-01-02", name="next"), root
    )
    assert new["revision_id"] != old
    if target == "manifest-file":
        (root / f"revision-{old}" / "manifest.json").unlink()
    elif target == "manifest-shape":
        replace_manifest(root, old, lambda m: m.update(observed_at_us=9007199254740993))
        with metadata(root) as db:
            manifest = db.execute("SELECT manifest FROM revisions WHERE id=?", (old,)).fetchone()[0]
        (root / f"revision-{old}" / "manifest.json").write_text(manifest, encoding="utf-8")
    else:
        with closing(sqlite3.connect(root / "crypto-v2.sqlite3")) as db, db:
            db.execute(
                "DELETE FROM revisions WHERE id=?"
                if target == "revision"
                else "UPDATE revisions SET sha256='bad' WHERE id=?",
                (old,),
            )
    with client(tmp_path, root) as c:
        for route in (f"/datasets/{series}/revisions/{old}", "/pins/" + pin["pin_id"]):
            result = c.get(BASE + route)
            assert result.status_code in (409, 410), result.text
            assert "data" not in result.json()
        assert c.get(BASE + f"/datasets/{series}/revisions/{uuid4()}").status_code == 410


def test_missing_artifacts_are_not_checked_or_advertised_available(tmp_path):
    root, _, revision, pin = seeded(tmp_path)
    for file in (root / f"revision-{revision}").glob("*.parquet"):
        file.unlink()
    with client(tmp_path, root) as c:
        result = c.get(BASE + "/pins/" + pin["pin_id"])
        assert result.status_code == 200, result.text
        assert result.json()["data"]["dataset"]["availability"]["artifacts"] == "not_checked"
        assert result.json()["data"]["dataset"]["availability"]["rerun"] == "unknown"


def test_exact_large_integer_strings_and_no_pin_schema_creation(tmp_path):
    root = tmp_path / "v2"
    item = source(tmp_path, [row()])
    revision = ingest(item, root)["revision_id"]
    # Synthetic metadata only: prove transport does not round exact strings >2**53.
    replace_manifest(root, revision, lambda m: m.update(observed_at_us="9007199254740993"))
    with metadata(root) as db:
        wire = db.execute("SELECT manifest FROM revisions WHERE id=?", (revision,)).fetchone()[0]
    (root / f"revision-{revision}" / "manifest.json").write_text(wire, encoding="utf-8")
    before = bytes_at(root)
    with client(tmp_path, root) as c:
        result = c.get(BASE + "/datasets")
        assert result.status_code == 200, result.text
        assert result.json()["data"]["items"][0]["manifest"]["observed_at_us"] == "9007199254740993"
        assert c.get(BASE + "/pins").json()["data"] == {"items": [], "next_after": None}
    with metadata(root) as db:
        assert not db.execute("SELECT 1 FROM sqlite_master WHERE name='dataset_pins'").fetchall()
    assert bytes_at(root) == before


def test_validation_security_and_no_browser_path(tmp_path):
    root, series, revision, _ = seeded(tmp_path)
    app = create_app(tmp_path / "owner", [], TOKEN, native_metadata_root=root)
    with TestClient(app, base_url=ORIGIN) as c:
        for path in (
            "/status",
            "/datasets",
            "/pins",
            f"/datasets/{series}/revisions/{revision}",
            f"/pins/{uuid4()}",
        ):
            assert c.get(BASE + path).status_code == 401
        login(c)
        for query in (
            "limit=0",
            "limit=101",
            "limit=abc",
            "after=../bad",
            "limit=1&limit=2",
            "root=C:/secret",
            "url=https://example.org",
            "instrument_id=i2_bad",
        ):
            assert c.get(BASE + "/datasets?" + query).status_code == 422
        assert c.get(BASE + "/status?path=x").status_code == 422
        assert c.get(BASE + "/pins?after=latest").status_code == 422
        assert c.get(BASE + "/pins/not-a-uuid").status_code == 422
        assert c.get(BASE + f"/pins/{uuid4()}").status_code == 404
        assert c.get(BASE + f"/datasets/{uuid4()}/revisions/{revision}").status_code == 422
        assert c.get(BASE + f"/datasets/{series}/revisions/latest").status_code == 422
        for headers in (
            {"Host": "localhost:8765"},
            {"Origin": "https://evil.test"},
            {"Sec-Fetch-Site": "cross-site"},
        ):
            assert c.get(BASE + "/status", headers=headers).status_code == 403
        assert c.post(BASE + "/pins", json={}, headers={"Origin": ORIGIN}).status_code == 403


def test_binding_and_nested_roots_fail_closed(tmp_path):
    root, _, _, _ = seeded(tmp_path)
    with closing(sqlite3.connect(root / "sync.sqlite3")) as db, db:
        db.execute("CREATE TABLE binding(owner TEXT)")
        db.execute("INSERT INTO binding VALUES(?)", (str(tmp_path / "other-owner"),))
    before = bytes_at(root)
    with client(tmp_path, root) as c:
        assert c.get(BASE + "/status").json()["data"]["state"] == "corrupt"
        assert c.get(BASE + "/datasets").status_code == 409
    assert bytes_at(root) == before
    with client(tmp_path, tmp_path / "owner" / "nested") as c:
        assert c.get(BASE + "/datasets").status_code == 503
    nested = tmp_path / "owner" / "nested"
    ingest(source(tmp_path, [row()], name="nested"), nested)
    with client(tmp_path, nested) as c:
        assert c.get(BASE + "/datasets").status_code == 409
    with pytest.raises(ValueError, match="absolute_native"):
        create_app(native_metadata_root=Path("relative"))


def test_wal_snapshot_survives_publication_between_pointer_and_manifest_reads(
    tmp_path, monkeypatch
):
    root, series, old, _ = seeded(tmp_path)
    incoming = source(tmp_path, [row("2025-01-02", event_id="2")], period="2025-01-02", name="next")
    paused, release = Event(), Event()
    original = Reader.dataset

    def pause(self, db, series, revision):
        paused.set()
        assert release.wait(15)
        return original(self, db, series, revision)

    with client(tmp_path, root) as c, ThreadPoolExecutor(max_workers=1) as pool:
        monkeypatch.setattr(Reader, "dataset", pause)
        pending = pool.submit(c.get, BASE + "/datasets")
        try:
            assert paused.wait(15)
            new = ingest(incoming, root)["revision_id"]
        finally:
            release.set()
        result = pending.result(timeout=15)
        assert result.status_code == 200, result.text
        manifest = result.json()["data"]["items"][0]["manifest"]
        assert manifest["revision_id"] == old
        assert list(manifest["partitions"]) == ["2025-01-01"]
        monkeypatch.setattr(Reader, "dataset", original)
        assert (
            c.get(BASE + "/datasets").json()["data"]["items"][0]["manifest"]["revision_id"] == new
        )


def test_uncommitted_publication_and_readonly_wal_sidecars(tmp_path):
    root, _, old, pin = seeded(tmp_path)
    incoming = source(tmp_path, [row("2025-01-02", event_id="2")], period="2025-01-02", name="next")
    paused, release = Event(), Event()

    def hook(point):
        if point == "transaction":
            paused.set()
            assert release.wait(15)

    with client(tmp_path, root) as c, ThreadPoolExecutor(max_workers=1) as pool:
        pending = pool.submit(ingest, incoming, root, hook=hook)
        try:
            assert paused.wait(15)
            assert (root / "crypto-v2.sqlite3-wal").exists()
            before = logical(root), bytes_at(root)
            assert (
                c.get(BASE + "/datasets").json()["data"]["items"][0]["manifest"]["revision_id"]
                == old
            )
            assert c.get(BASE + "/pins/" + pin["pin_id"]).status_code == 200
            assert (logical(root), bytes_at(root)) == before
        finally:
            release.set()
        new = pending.result(timeout=15)["revision_id"]
        assert (
            c.get(BASE + "/datasets").json()["data"]["items"][0]["manifest"]["revision_id"] == new
        )


def test_page_response_byte_cap(tmp_path, monkeypatch):
    root, _, _, _ = seeded(tmp_path)
    monkeypatch.setattr("liqva.native_metadata.MAX_RESPONSE_BYTES", 100)
    with client(tmp_path, root) as c:
        assert c.get(BASE + "/datasets").status_code == 413
        assert c.get(BASE + "/pins").status_code == 413


def test_pin_pagination_cross_series_and_heavy_independence(tmp_path):
    root, series, revision, pin = seeded(tmp_path)
    another = create_owned(root, series, revision)
    other_item = source(tmp_path, [row()], symbol="ETHUSDT", name="other-series")
    other = ingest(other_item, root)["revision_id"]
    with client(tmp_path, root) as c:
        with c.app.state.store.heavy:
            first = c.get(BASE + "/pins?limit=1").json()["data"]
            assert first["next_after"] == min(pin["pin_id"], another["pin_id"])
            second = c.get(
                BASE + "/pins", params={"limit": 1, "after": first["next_after"]}
            ).json()["data"]
            assert second["next_after"] is None
            assert first["items"] + second["items"] == sorted(
                [pin, another], key=lambda p: p["pin_id"]
            )
            assert c.get(BASE + f"/datasets/{series}/revisions/{other}").status_code == 410
            assert (
                c.get(BASE + f"/datasets/{other_item.series.id}/revisions/{revision}").status_code
                == 410
            )
            assert c.get(BASE + "/datasets").status_code == 200


@pytest.mark.parametrize("name", ["crypto-v2.sqlite3", "crypto-v2.sqlite3-shm", "sync.sqlite3"])
def test_hardlinked_metadata_or_sidecar_rejected_without_writes(tmp_path, name):
    root, _, _, _ = seeded(tmp_path)
    original = root / name
    if original.exists():
        original.replace(tmp_path / "linked-target")
    else:
        (tmp_path / "linked-target").write_bytes(b"protected-original")
    try:
        original.hardlink_to(tmp_path / "linked-target")
    except OSError as exc:
        pytest.skip(f"physical hardlink unavailable: {exc}")
    before = (tmp_path / "linked-target").read_bytes()
    with client(tmp_path, root) as c:
        assert c.get(BASE + "/status").json()["data"]["state"] == "corrupt"
        assert c.get(BASE + "/datasets").status_code == 409
    assert (tmp_path / "linked-target").read_bytes() == before
