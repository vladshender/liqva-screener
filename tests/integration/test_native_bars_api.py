"""Native chart HTTP regressions through the actual reader and source resolver."""

from concurrent.futures import ThreadPoolExecutor
import hashlib
from threading import Event
from uuid import uuid4

import duckdb
from fastapi.testclient import TestClient
import pytest

from liqva import sdk
from liqva.api import ORIGIN, create_app
from liqva.crypto_ingest import ingest, writer_root
from liqva.domain.completed_bars import NATIVE_QUALITY
from liqva.domain.v2 import MAX_TIME_US
from liqva.ownership import owner
from liqva.sdk_bars import CompletedBarStream
from tests.integration.test_api import TOKEN, login
from tests.integration.test_crypto_ingest import row, source
from tests.integration.test_native_metadata import bytes_at, logical
from tests.integration.test_source_evidence import client, fixture
from tests.integration.test_study_jobs import MINUTE, START


def chart(ref, **overrides):
    return (
        f"/api/v2/native/datasets/{ref['series_id']}/revisions/{ref['revision_id']}/bars",
        {
            "from_us": str(START),
            "to_us": str(START + 5 * MINUTE),
            "as_of_us": str(START + 5 * MINUTE),
            "tf": "1m",
        }
        | overrides,
    )


def get(http, ref, **overrides):
    url, query = chart(ref, **overrides)
    return http.get(url, params=query)


def test_exact_bars_gap_anchor_provenance_and_readonly(tmp_path, monkeypatch):
    owned, root, ref, card, proof, register = fixture(
        tmp_path,
        monkeypatch,
        rows=[
            row(event_id="1", price="1.00000001", qty="0.40000001", offset=7),
            row(event_id="2", price="2.00000002", qty="0.10000002", offset=7, maker="true"),
            row(event_id="3", price="9", offset=60_000),
            row(event_id="4", price="3", qty="0.2", offset=120_000),
            row(event_id="5", price="4", qty="0.1", offset=180_000, maker="true"),
            row(event_id="6", price="8", offset=240_000),
        ],
    )
    card["overrides"] = [
        {
            "start_us": str(START + MINUTE),
            "end_us": str(START + 2 * MINUTE),
            "coverage": "unknown",
        }
    ]
    register()
    before = logical(root), bytes_at(root), bytes_at(tmp_path / "inbox")
    with client(owned, root) as (http, _, _):
        response = get(http, ref, as_of_us=str(START + 5 * MINUTE - 1))
        assert response.status_code == 200, response.text
        wire = response.json()
        assert wire["meta"]["contract_version"] == "native-bars-v1"
        assert wire["meta"]["truncated"] is False
        data = wire["data"]
        assert {k: data["dataset"][k] for k in card["binding"] if k in data["dataset"]} == {
            k: card["binding"][k]
            for k in ("series_id", "revision_id", "manifest_sha256", "identity")
        }
        assert data["availability"] == "latest-final-not-point-in-time"
        assert data["quality"]["policy"] == "published-source-complete-v1"
        admission = data["quality"]["source_admission"]
        assert admission["record_sha256"] == hashlib.sha256(proof.read_bytes()).hexdigest()
        assert len(admission["quality_sha256"]) == 64
        assert admission["range"] == {"start_us": str(START), "end_us": str(START + 4 * MINUTE)}
        assert data["request"]["anchor_us"] == str(START) and data["request"]["warmup"] == "none"
        first, gap, resumed, tail = data["bars"]
        assert [b["start_us"] for b in data["bars"]] == [str(START + i * MINUTE) for i in range(4)]
        assert [first[k] for k in ("open", "high", "low", "close")] == [
            "1.00000001",
            "2.00000002",
            "1.00000001",
            "2.00000002",
        ]
        assert [first[k] for k in ("volume_base", "delta_base", "cvd_base")] == [
            "0.50000003",
            "0.29999999",
            "0.29999999",
        ]
        assert first["quote_volume"] == "0.6000000560000005"
        assert first["aggregate_event_count"] == "2" and first["execution_count"] is None
        assert not first["partial_start"] and first["segment_start_us"] == str(START)
        assert_unknown(gap, "declared_unknown")
        assert resumed["partial_start"] and resumed["segment_start_us"] == str(START + 2 * MINUTE)
        assert resumed["segment_id"] == tail["segment_id"] != first["segment_id"]
        assert [b["cvd_base"] for b in (resumed, tail)] == ["0.20000000", "0.10000000"]
        assert tail["algorithm_available_at_us"] == str(START + 4 * MINUTE)

        clipped = get(
            http, ref, from_us=str(START + MINUTE + 1), to_us=str(START + 4 * MINUTE + 1)
        ).json()["data"]
        assert clipped["request"]["anchor_us"] == str(START + 2 * MINUTE)
        assert len(clipped["bars"]) == 2 and clipped["bars"][0]["partial_start"] is False
        assert clipped["bars"][0]["cvd_base"] == "0.20000000"
        assert get(http, ref, as_of_us=str(START + MINUTE - 1)).json()["data"]["bars"] == []
        assert not hasattr(http.app.state, "historical_sync")
    assert (logical(root), bytes_at(root), bytes_at(tmp_path / "inbox")) == before


def assert_unknown(bar, reason):
    assert bar["coverage"] == "unknown"
    assert bar["reasons"] == bar["unavailable_reason"] == bar["cvd_unavailable_reason"] == reason
    assert all(
        bar[k] is None
        for k in (
            "open",
            "high",
            "low",
            "close",
            "volume_base",
            "buy_base",
            "sell_base",
            "delta_base",
            "delta_percent",
            "cvd_base",
            "quote_volume",
            "segment_id",
            "segment_start_us",
            "aggregate_event_count",
            "execution_count",
        )
    )


@pytest.mark.parametrize(
    "tf,minutes",
    [("1m", 1), ("5m", 5), ("15m", 15), ("1h", 60), ("4h", 240), ("1d", 1440)],
)
def test_unqualified_nonzero_input_and_cutoff(tmp_path, monkeypatch, tf, minutes):
    owned, root, ref, _, proof, _ = fixture(tmp_path, monkeypatch)
    proof.unlink()
    step = minutes * MINUTE
    with client(owned, root) as (http, _, _):
        response = get(http, ref, tf=tf, to_us=str(START + 2 * step), as_of_us=str(START + step))
        assert response.status_code == 200, response.text
        data = response.json()["data"]
        assert data["quality"] == {"policy": NATIVE_QUALITY, "source_admission": None}
        (bar,) = data["bars"]
        assert bar["end_us"] == str(START + step)
        assert_unknown(bar, "coverage_not_proven")


def test_exact_old_revision_missing_foreign_and_both_busy_guards(tmp_path, monkeypatch):
    owned, root, ref, _, _, _ = fixture(tmp_path, monkeypatch)
    newer = ingest(
        source(tmp_path, [row("2025-01-02", event_id="20")], period="2025-01-02", name="next"),
        root,
    )
    foreign = ingest(source(tmp_path, [row()], symbol="ETHUSDT", name="foreign"), root)
    with client(owned, root) as (http, jobs, _):
        assert get(http, ref).json()["data"]["dataset"]["revision_id"] == ref["revision_id"]
        assert (
            get(http, ref | {"revision_id": newer["revision_id"]}).json()["data"]["quality"][
                "source_admission"
            ]
            is None
        )
        for revision in (str(uuid4()), foreign["revision_id"]):
            response = get(http, ref | {"revision_id": revision})
            assert response.status_code == 410
            assert response.json()["error"]["code"] == "revision_unavailable"
        with jobs.store.heavy:
            response = get(http, ref)
            assert response.status_code == 429 and response.headers["retry-after"] == "1"
            assert response.json()["error"]["code"] == "capacity_busy"
        with writer_root(root):
            response = get(http, ref)
            assert response.status_code == 429
            assert response.json()["error"]["code"] == "capacity_busy"
        assert get(http, ref).status_code == 200


def test_rejects_bounds_parameters_and_scan_budgets_before_native_open(tmp_path, monkeypatch):
    owned, root, ref, _, _, _ = fixture(tmp_path, monkeypatch)
    url, params = chart(ref)
    with client(owned, root) as (http, _, _):
        monkeypatch.setattr(sdk.duckdb, "connect", lambda *a, **k: pytest.fail("native opened"))
        for bad in (
            {"tf": "2h"},
            {"tf": "1w"},
            {"as_of_us": str(MAX_TIME_US + 1)},
            {"from_us": "-1"},
            {"from_us": str(START + 6 * MINUTE)},
            {"to_us": "1e16"},
            {"as_of_us": "1" * 100},
            {"from_us": "00"},
            {"quality_policy": "complete"},
            {"root": "outside"},
            {"anchor_us": "0"},
        ):
            assert get(http, ref, **bad).status_code == 422
        assert (
            http.get(url, params={k: v for k, v in params.items() if k != "as_of_us"}).status_code
            == 422
        )
        assert http.get(url, params=[*params.items(), ("tf", "1m")]).status_code == 422
        assert get(http, ref | {"series_id": "legacy"}).status_code == 422
        assert get(http, ref | {"revision_id": "latest"}).status_code == 422
        response = get(http, ref, to_us=str(START + 2001 * MINUTE), as_of_us=str(START))
        assert (
            response.status_code == 413 and response.json()["error"]["code"] == "native_bar_limit"
        )
        for limit in ("MAX_SELECTED_BYTES", "MAX_SELECTED_ROWS"):
            with monkeypatch.context() as patch:
                patch.setattr(f"liqva.services.native_bars.{limit}", 1)
                assert get(http, ref, to_us=str(START + MINUTE)).status_code == 413


def test_slot_cap_accepted_and_security_and_unconfigured(tmp_path, monkeypatch):
    owned, root, ref, _, _, _ = fixture(tmp_path, monkeypatch)
    app = create_app(owned, [], TOKEN, native_metadata_root=root)
    url, query = chart(ref)
    with TestClient(app, base_url=ORIGIN) as http:
        assert http.get(url, params=query).status_code == 401
        login(http)
        assert (
            http.get(url, params=query, headers={"Origin": "https://other.example"}).status_code
            == 403
        )
        assert http.get(url, params=query, headers={"Host": "localhost:8765"}).status_code == 403
        response = get(
            http, ref, to_us=str(START + 2000 * MINUTE), as_of_us=str(START + 2000 * MINUTE)
        )
        assert response.status_code == 200 and len(response.json()["data"]["bars"]) == 2000
    for configured, code in (
        (None, "native_store_unconfigured"),
        (tmp_path / "missing", "native_store_unavailable"),
    ):
        with client(owned, configured) as (http, _, _):
            response = get(http, ref)
            assert response.status_code == 503 and response.json()["error"]["code"] == code
    assert not (tmp_path / "missing").exists()


def test_invalid_artifacts_and_absent_writer_lock_are_not_repaired(tmp_path, monkeypatch):
    owned, root, ref, _, _, _ = fixture(tmp_path, monkeypatch)
    artifact = next(root.glob("revision-*/*.parquet"))
    with client(owned, root) as (http, _, _):
        artifact.write_bytes(artifact.read_bytes() + b"corrupt")
        response = get(http, ref)
        assert (
            response.status_code == 409
            and response.json()["error"]["code"] == "native_bars_read_failed"
        )
        assert artifact.read_bytes().endswith(b"corrupt")
        lock = root / "writer.lock"
        lock.unlink()
        response = get(http, ref)
        assert response.status_code == 409 and not lock.exists()


@pytest.mark.parametrize("fault", ["failure", "incomplete", "disconnect", "disconnect-at-close"])
def test_no_partial_success_and_reservations_survive_native_close(tmp_path, monkeypatch, fault):
    owned, root, ref, _, _, _ = fixture(tmp_path, monkeypatch)
    entered, release, disconnect = Event(), Event(), Event()
    app = create_app(owned, [], TOKEN, native_metadata_root=root)

    async def disconnectible(scope, receive, send):
        async def receive_chart():
            if (
                scope["type"] == "http"
                and (b"x-test-disconnect", b"1") in scope["headers"]
                and disconnect.is_set()
            ):
                return {"type": "http.disconnect"}
            return await receive()

        await app(scope, receive_chart, send)

    original_next = CompletedBarStream.__next__
    original_connect = sdk.duckdb.connect
    seen = []

    class DelayedClose:
        def __init__(self, *args, **kwargs):
            self.native = original_connect(*args, **kwargs)

        def __getattr__(self, key):
            return getattr(self.native, key)

        def close(self):
            if fault == "disconnect-at-close":
                disconnect.set()
                assert seen[0].reader.control.cancelled.wait(10)
            entered.set()
            try:
                assert release.wait(10)
            finally:
                self.native.close()

    def next_batch(stream):
        if not seen:
            batch = original_next(stream)
            assert batch
            seen.append(stream)
            return batch
        if fault == "failure":
            raise duckdb.IOException("private_path must not leak")
        if fault == "incomplete":
            stream.close()
            raise StopIteration
        if fault == "disconnect-at-close":
            return original_next(stream)
        disconnect.set()
        assert stream.reader.control.cancelled.wait(10)
        stream.reader.check()
        pytest.fail("cancelled SDK reader continued")

    with TestClient(disconnectible, base_url=ORIGIN) as http:
        login(http)
        store = app.state.store
        with monkeypatch.context() as patch, ThreadPoolExecutor(1) as pool:
            patch.setattr(sdk.duckdb, "connect", DelayedClose)
            patch.setattr(CompletedBarStream, "__next__", next_batch)
            url, query = chart(ref)
            pending = pool.submit(http.get, url, params=query, headers={"x-test-disconnect": "1"})
            try:
                assert entered.wait(10)
                assert seen and not pending.done() and store.heavy.locked()
                with pytest.raises(ValueError, match="owned_by_app_or_headless"), owner(owned):
                    pass
                with pytest.raises(ValueError, match="writer_busy"), writer_root(root):
                    pass
                assert get(http, ref).status_code == 429
            finally:
                release.set()
            response = pending.result(10)
        assert not store.heavy.locked()
        assert response.status_code == 409 and "data" not in response.json()
        assert response.json()["error"]["code"] == (
            "query_cancelled" if fault.startswith("disconnect") else "native_bars_read_failed"
        )
        assert "private_path" not in response.text
        disconnect.clear()
        assert get(http, ref).status_code == 200
