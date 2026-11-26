"""Focused independent-review reproductions using tiny synthetic sources."""

from dataclasses import replace
from pathlib import Path
import zipfile

import duckdb
import pytest

from liqva.domain import PERP_EXCLUSION, Span
from liqva.domain.indicators import DAY, MINUTE
from liqva.services.bars import Bars
from liqva.services.pairs import read_pairs
from liqva.storage import series_key
from tests.integration.test_storage import changed, reserve, run, setup

START = 1794873600000000


def test_replacement_preserves_verified_facts_and_other_date(tmp_path: Path) -> None:
    store, sources, jobs = setup(tmp_path)
    try:
        source = sources[0]
        assert run(jobs, source)["state"] == "succeeded"
        other = replace(
            changed(source, "1,100,1,100,1794960000000000,false,true\n", day="2026-11-18"),
            complete=(),
            excluded=(),
        )
        jobs.sources[other.source_file_id] = other
        assert run(jobs, other)["state"] == "succeeded"
        before = store.snapshot(series_key(source.identity))
        with zipfile.ZipFile(source.root / source.relative) as archive:
            rows = archive.read(archive.namelist()[0]).decode()
        # Drop a trade while retaining exactly the same verified spans.
        short = changed(source, "\n".join(rows.splitlines()[:-1]) + "\n")
        jobs.sources[short.source_file_id] = short
        assert run(jobs, short)["error"] == "facts_regression"
        assert store.snapshot(series_key(source.identity)) == before
        extended = changed(
            source, rows + "9999999999999999,100,0.1,10,1794873840000001,false,true\n"
        )
        jobs.sources[extended.source_file_id] = extended
        for phase in ("native_ready", "before_rename", "after_rename", "before_commit"):
            job_id = reserve(jobs, extended)

            def fail(point: str) -> None:
                if point == phase:
                    raise OSError("synthetic fault")

            jobs.run(job_id, fail)
            assert store.job(job_id)["state"] == "failed"
            assert store.snapshot(series_key(source.identity)) == before
        job_id = reserve(jobs, extended)

        def cancel(point: str) -> None:
            if point == "native_ready":
                jobs.cancel(job_id)

        jobs.run(job_id, cancel)
        assert store.job(job_id)["state"] == "cancelled"
        assert store.snapshot(series_key(source.identity)) == before
        assert run(jobs, extended)["state"] == "succeeded"
        after = store.snapshot(series_key(source.identity))
        assert after["partitions"][other.day] == before["partitions"][other.day]
        assert store.snapshot(series_key(source.identity), before["revision_id"]) == before
        old = before["partitions"][source.day]["files"][0]["path"]
        new = after["partitions"][source.day]["files"][0]["path"]
        with duckdb.connect() as db:
            assert (
                db.execute(
                    "SELECT count(*) FROM read_parquet(?)", [str(store.artifact(new))]
                ).fetchone()[0]
                == 8
            )
            assert (
                db.execute(
                    "SELECT count(*) FROM read_parquet(?)", [str(store.artifact(old))]
                ).fetchone()[0]
                == 7
            )
    finally:
        jobs.close()
        store.close()


@pytest.mark.parametrize("tf", [60, 300, 900])
def test_missing_partition_preserves_known_exclusion(tmp_path: Path, tf: int) -> None:
    store, sources, jobs = setup(tmp_path)
    day = PERP_EXCLUSION[0] // DAY * DAY
    width = tf * 1000000
    try:
        spot = replace(
            changed(sources[0], f"1,100,1,100,{day},false,true\n", day="2026-11-16"),
            complete=(Span(day, day + DAY),),
            excluded=(),
        )
        jobs.sources[spot.source_file_id] = spot
        for source in (spot, sources[1]):
            assert run(jobs, source)["state"] == "succeeded"
        ids = [series_key(s.identity) for s in (spot, sources[1])]
        start = (PERP_EXCLUSION[0] // width - 1) * width
        end = (PERP_EXCLUSION[1] // width + 2) * width
        bars = Bars(store)
        _, perp = bars.read(ids[1], start, end, tf)
        _, alone = bars.read(ids[0], start, end, tf)
        _, pairs = read_pairs(bars, *ids, start, end, tf, None, None)
        for p, s, pair in zip(perp, alone, pairs, strict=True):
            overlaps = (
                int(p["start_us"]) < PERP_EXCLUSION[1] and int(p["end_us"]) > PERP_EXCLUSION[0]
            )
            assert p["coverage"] == ("excluded" if overlaps else "unknown")
            assert set(p["reasons"].split(",")) == (
                {"excluded", "unknown"} if overlaps else {"unknown"}
            )
            assert p["cvd_base"] is p["volume_base"] is None
            assert s["coverage"] == "complete"
            assert pair["shared_coverage"] == p["coverage"]
            assert pair["spot"]["cvd_base"] is pair["opposite_delta"] is None
        _, different_date = bars.read(ids[1], start - DAY, end - DAY, tf)
        assert all(p["coverage"] == "unknown" and p["reasons"] == "unknown" for p in different_date)
    finally:
        jobs.close()
        store.close()


def test_cvd_output_domain_prefix_anchor_and_pairs(tmp_path: Path) -> None:
    from liqva.storage import StorageError

    store, sources, jobs = setup(tmp_path)
    qty = "600000000000000000000000000000"
    try:
        ids = []
        for source in sources[:2]:
            is_spot = source.identity.market.value == "spot"
            stamp = START if is_spot else START // 1000
            step = 15 * MINUTE if is_spot else 15 * MINUTE // 1000
            suffix = ",true" if is_spot else ""
            rows = "".join(
                f"{i + 1},0.00000001,{qty},6000000000000000000000,{stamp + i * step},false{suffix}\n"
                for i in range(2)
            )
            new = replace(
                changed(source, rows), complete=(Span(START, START + 30 * MINUTE),), excluded=()
            )
            jobs.sources[new.source_file_id] = new
            assert run(jobs, new)["state"] == "succeeded"
            ids.append(series_key(new.identity))
        bars = Bars(store)
        for series in ids:
            first = bars.read(series, START, START + 15 * MINUTE, 900)[1]
            assert first[0]["cvd_base"] == qty + ".00000000"
            for start in (START, START + 15 * MINUTE):
                for anchor in (None, START):
                    with pytest.raises(StorageError, match="numeric_out_of_domain"):
                        bars.read(series, start, START + 30 * MINUTE, 900, anchor=anchor)
            anchored = bars.read(
                series, START + 15 * MINUTE, START + 30 * MINUTE, 900, anchor=START + 15 * MINUTE
            )[1]
            assert anchored[0]["cvd_base"] == qty + ".00000000"
        assert len(read_pairs(bars, *ids, START, START + 15 * MINUTE, 900, None, None)[1]) == 1
        for start in (START, START + 15 * MINUTE):
            with pytest.raises(StorageError, match="numeric_out_of_domain"):
                read_pairs(bars, *ids, start, START + 30 * MINUTE, 900, None, None)
        assert not store.heavy.locked()
    finally:
        jobs.close()
        store.close()


@pytest.mark.parametrize("mode", ["success", "exception", "cancel", "deadline"])
def test_pair_owns_slot_until_worker_exit(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, mode: str
) -> None:
    from threading import Event, Thread
    import time
    import liqva.services.pairs as pairs
    from liqva.services.bars import QueryControl
    from liqva.storage import StorageError

    store, sources, jobs = setup(tmp_path)
    entered, release = Event(), Event()
    thread = None
    try:
        for source in sources[:2]:
            assert run(jobs, source)["state"] == "succeeded"
        ids = [series_key(s.identity) for s in sources[:2]]
        original = pairs.shared_bars
        controls = []
        original_read = Bars._read

        def observe(self, *args, **kwargs):
            controls.append(kwargs["control"])
            return original_read(self, *args, **kwargs)

        monkeypatch.setattr(Bars, "_read", observe)

        def pause(*args):
            entered.set()
            assert release.wait(5)
            if mode == "exception":
                raise RuntimeError("synthetic failure")
            return original(*args)

        monkeypatch.setattr(pairs, "shared_bars", pause)
        control = QueryControl()
        errors = []

        def worker():
            try:
                read_pairs(Bars(store), *ids, START, START + 5 * MINUTE, 60, None, None, control)
            except Exception as exc:
                errors.append(str(exc))

        thread = Thread(target=worker)
        thread.start()
        assert entered.wait(5)
        assert controls == [control, control]
        if mode == "cancel":
            control.cancel()
        elif mode == "deadline":
            control.deadline = time.monotonic() - 1
        assert store.heavy.locked()
        with pytest.raises(StorageError, match="capacity_busy"):
            Bars(store).read(ids[0], START, START + MINUTE, 60)
        assert len(store.series()) == 2  # lightweight metadata remains available
        release.set()
        thread.join(5)
        assert not thread.is_alive()
        assert errors == (
            []
            if mode == "success"
            else ["synthetic failure"]
            if mode == "exception"
            else ["query_cancelled"]
        )
        assert not store.heavy.locked()
    finally:
        release.set()
        if thread:
            thread.join(5)
        jobs.close()
        store.close()


def test_numeric_api_error_is_422_not_missing_data(tmp_path: Path) -> None:
    from fastapi.testclient import TestClient
    from liqva.api import ORIGIN, create_app
    from tests.integration.test_api import TOKEN, login

    store, sources, jobs = setup(tmp_path)
    try:
        qty = "600000000000000000000000000000"
        ids = []
        for source in sources[:2]:
            spot = source.identity.market.value == "spot"
            stamp = START if spot else START // 1000
            step = 15 * MINUTE if spot else 15 * MINUTE // 1000
            suffix = ",true" if spot else ""
            new = replace(
                changed(
                    source,
                    "".join(
                        f"{i + 1},0.00000001,{qty},6000000000000000000000,{stamp + i * step},false{suffix}\n"
                        for i in range(2)
                    ),
                ),
                complete=(Span(START, START + 30 * MINUTE),),
                excluded=(),
            )
            jobs.sources[new.source_file_id] = new
            assert run(jobs, new)["state"] == "succeeded"
            ids.append(series_key(new.identity))
    finally:
        jobs.close()
        store.close()
    with TestClient(create_app(tmp_path / "store", [], TOKEN), base_url=ORIGIN) as client:
        login(client)
        params = {
            "from_us": str(START + 15 * MINUTE),
            "to_us": str(START + 30 * MINUTE),
            "tf": "15m",
        }
        for url, extra in [
            (f"/api/v1/series/{ids[0]}/bars", {}),
            ("/api/v1/pairs", {"spot_series_id": ids[0], "perp_series_id": ids[1]}),
        ]:
            response = client.get(url, params={**params, **extra})
            assert response.status_code == 422, response.text
            assert response.json()["error"]["code"] == "numeric_out_of_domain"
            assert "data" not in response.json()
            assert str(tmp_path) not in response.text


@pytest.mark.parametrize("mode", ["disconnect", "http_cancel"])
def test_pair_http_lifecycle_retains_slot(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, mode: str
) -> None:
    import asyncio
    from threading import Event
    import liqva.services.pairs as pairs
    from liqva.api import run_query
    from liqva.storage import StorageError

    store, sources, jobs = setup(tmp_path)
    entered, release, exited = Event(), Event(), Event()
    try:
        for source in sources[:2]:
            assert run(jobs, source)["state"] == "succeeded"
        ids = [series_key(s.identity) for s in sources[:2]]
        original = pairs.shared_bars
        controls = []

        def pause(*args):
            entered.set()
            assert release.wait(5)
            return original(*args)

        monkeypatch.setattr(pairs, "shared_bars", pause)

        def worker(*args, control):
            controls.append(control)
            try:
                return read_pairs(*args, control=control)
            finally:
                exited.set()

        class Request:
            async def is_disconnected(self):
                return mode == "disconnect" and entered.is_set()

        async def exercise():
            task = asyncio.create_task(
                run_query(
                    Request(), worker, Bars(store), *ids, START, START + 5 * MINUTE, 60, None, None
                )
            )
            try:
                assert await asyncio.to_thread(entered.wait, 5)
                if mode == "http_cancel":
                    task.cancel()
                    with pytest.raises(asyncio.CancelledError):
                        await task
                else:
                    for _ in range(100):
                        if controls[0].cancelled.is_set():
                            break
                        await asyncio.sleep(0.01)
                assert controls[0].cancelled.is_set()
                assert not exited.is_set() and store.heavy.locked()
                release.set()
                if mode == "disconnect":
                    with pytest.raises(StorageError, match="query_cancelled"):
                        await task
                assert await asyncio.to_thread(exited.wait, 5)
                assert not store.heavy.locked()
            finally:
                release.set()
                if not task.done():
                    task.cancel()
                await asyncio.gather(task, return_exceptions=True)

        asyncio.run(exercise())
    finally:
        release.set()
        jobs.close()
        store.close()


def test_json_bounds_and_span_limit_before_derivation(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    import json
    import liqva.ingest as ingest
    from scripts.provision_fixture import provision

    provision(tmp_path)
    monkeypatch.setattr(ingest, "MAX_REGISTRY_BYTES", 8)
    with pytest.raises(ValueError, match="json_byte_limit"):
        ingest.catalogue(tmp_path)
    monkeypatch.setattr(ingest, "MAX_REGISTRY_BYTES", 256 * 1024)
    monkeypatch.setattr(ingest, "MAX_QUALIFICATION_BYTES", 8)
    with pytest.raises(ValueError, match="json_byte_limit"):
        ingest.catalogue(tmp_path)
    monkeypatch.setattr(ingest, "MAX_QUALIFICATION_BYTES", 256 * 1024)
    registry = tmp_path / "sources.json"
    registry.write_text(json.dumps([{}] * 101))
    with pytest.raises(ValueError, match="invalid_source_registry"):
        ingest.catalogue(tmp_path)
    provision(tmp_path)
    qualification = tmp_path / "source_spot_raw.json"
    body = json.loads(qualification.read_text())
    # Invalid span content proves limit rejection occurs before Span/epoch conversion.
    body["complete_spans"] = [None] * 1441
    qualification.write_text(json.dumps(body))
    with pytest.raises(ValueError, match="qualification_span_limit"):
        ingest.catalogue(tmp_path)


def test_zip_preflight_precedes_constructor_in_parser_and_worker(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    import liqva.ingest as ingest

    store, sources, jobs = setup(tmp_path)
    try:
        source = sources[0]
        with zipfile.ZipFile(source.root / source.relative) as archive:
            rows = archive.read(archive.namelist()[0]).decode()
        hostile = changed(source, rows)
        with zipfile.ZipFile(hostile.root / hostile.relative, "a") as archive:
            archive.writestr("second.csv", "small")

        def forbidden(*args, **kwargs):
            raise AssertionError("ZipFile constructor reached")

        monkeypatch.setattr(zipfile, "ZipFile", forbidden)
        with (hostile.root / hostile.relative).open("rb") as handle:
            with pytest.raises(ValueError, match="zip_single_csv_required"):
                list(ingest.zip_trades(handle, hostile.identity, hostile.day))
        jobs.sources[hostile.source_file_id] = hostile
        assert run(jobs, hostile)["error"] == "validation_failed"
        monkeypatch.setattr(ingest, "MAX_ZIP", 8)
        with (source.root / source.relative).open("rb") as handle:
            with pytest.raises(ValueError, match="zip_size_limit"):
                list(ingest.zip_trades(handle, source.identity, source.day))
        assert run(jobs, source)["error"] == "validation_failed"
        assert not store.series()
    finally:
        jobs.close()
        store.close()


def test_zip_directory_bound_and_zip64(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    import struct
    import liqva.ingest as ingest

    path = tmp_path / "input.zip"
    with zipfile.ZipFile(path, "w") as archive:
        archive.writestr("input.csv", "1,100,1,100,1794873600000000,false,true\n")
    original = path.read_bytes()
    end = len(original) - 22
    _, disk, cd_disk, n_disk, n, size, offset, comment = struct.unpack("<4s4H2LH", original[end:])
    zip64 = struct.pack("<4sQ2H2L4Q", b"PK\x06\x06", 44, 45, 45, 0, 0, 1, 1, size, offset)
    locator = struct.pack("<4sLQL", b"PK\x06\x07", 0, end, 1)
    path.write_bytes(
        original[:end]
        + zip64
        + locator
        + struct.pack(
            "<4s4H2LH", b"PK\x05\x06", disk, cd_disk, 65535, 65535, 0xFFFFFFFF, 0xFFFFFFFF, comment
        )
    )
    with path.open("rb") as handle:
        ingest.zip_preflight(handle)
        with zipfile.ZipFile(handle) as archive:
            assert archive.namelist() == ["input.csv"]
    # Forge a large directory declaration in tiny bytes; reject before constructor.
    hostile = bytearray(original)
    struct.pack_into("<L", hostile, end + 12, ingest.MAX_ZIP_DIRECTORY + 1)
    path.write_bytes(hostile)

    def forbidden(*args, **kwargs):
        raise AssertionError("metadata allocation reached")

    monkeypatch.setattr(zipfile, "ZipFile", forbidden)
    with path.open("rb") as handle, pytest.raises(ValueError, match="zip_metadata_limit"):
        list(
            ingest.zip_trades(
                handle,
                ingest.Identity(ingest.Market.SPOT, ingest.Feed.RAW, ingest.Profile.FIXTURE),
                "2026-11-17",
            )
        )


def test_unavailable_store_requires_isolated_reimport(tmp_path: Path) -> None:
    from fastapi.testclient import TestClient
    from liqva.api import ORIGIN, create_app
    from liqva.storage import StorageError, Store, file_hash
    from liqva.services.jobs import Jobs
    from tests.integration.test_api import TOKEN, login

    store, sources, jobs = setup(tmp_path)
    source = sources[0]
    try:
        first = run(jobs, source)
        assert first["state"] == "succeeded"
        series = series_key(source.identity)
        snapshot = store.snapshot(series)
        artifact = store.artifact(snapshot["partitions"][source.day]["files"][1]["path"])
    finally:
        jobs.close()
        store.close()
    # Corruption is confined to a disposable synthetic fixture store.
    artifact.write_bytes(b"synthetic corrupt bars")
    corrupt_hash = file_hash(artifact)
    with TestClient(create_app(tmp_path / "store", sources, TOKEN), base_url=ORIGIN) as client:
        login(client)
        for revision in (None, first["revision_id"]):
            params = {"from_us": str(START), "to_us": str(START + MINUTE), "tf": "1m"}
            if revision:
                params["revision_id"] = revision
            response = client.get(f"/api/v1/series/{series}/bars", params=params)
            assert response.status_code == 410
            assert response.json()["error"]["code"] == "revision_unavailable"
        assert run(client.app.state.jobs, source)["error"] == "revision_unavailable"
    new_store = Store(tmp_path / "new-isolated-store")
    new_jobs = Jobs(new_store, sources)
    try:
        imported = run(new_jobs, source)
        assert imported["state"] == "succeeded"
        assert imported["revision_id"] != first["revision_id"]
        rows = Bars(new_store).read(series, START, START + MINUTE, 60)[1]
        assert rows[0]["volume_base"] == "0.70000000"
        with pytest.raises(StorageError, match="revision_unavailable"):
            new_store.snapshot(series, first["revision_id"])
    finally:
        new_jobs.close()
        new_store.close()
    assert artifact.is_file() and file_hash(artifact) == corrupt_hash
