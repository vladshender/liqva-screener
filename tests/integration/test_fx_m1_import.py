"""Import of MT5 files through the application: the folder, the job and its refusals.

Synthetic data only. The rules of the import itself are tested in tests/unit/test_fx_m1.py.
"""

from contextlib import closing
from datetime import datetime, timedelta
import os
import sqlite3
import threading

from fastapi.testclient import TestClient
import pytest

from liqva import fx_m1
from liqva.api import ORIGIN, create_app
from liqva.hypothesis_run import compute
from liqva.services import fx_m1_import
from liqva.services.fx_m1_import import FxM1Import
from liqva.storage import Store, StorageError
from tests.integration.test_api import TOKEN, login
from tests.unit.test_fx_m1 import WEEK, csv, us, write

pytest_plugins = ["tests.integration.test_hypothesis_jobs"]

BASE = "/api/v2/fx/m1-import"
DEMO = "MetaQuotes-Demo"
OTHER = "Second-Server"
NEXT = WEEK + timedelta(days=7)


def named(start: datetime, minutes: int, symbol: str = "EURUSD") -> str:
    end = start + timedelta(minutes=minutes - 1)
    return f"{symbol}_M1_{start:%Y%m%d%H%M}_{end:%Y%m%d%H%M}.csv"


def export(inbox, start=WEEK, minutes=60, symbol="EURUSD", **options):
    """One MT5 file under its usual name."""
    return write(inbox, named(start, minutes, symbol), csv(start, minutes, **options))


def stored(root):
    """Everything the store holds, without the random revision ids."""
    with closing(sqlite3.connect(root / fx_m1.DATABASE)) as db:
        return {
            "bars": db.execute("SELECT * FROM bars ORDER BY series_id, time_us").fetchall(),
            "sources": db.execute("SELECT * FROM sources ORDER BY source_order").fetchall(),
            "series": db.execute("SELECT * FROM series ORDER BY series_id").fetchall(),
            "revisions": db.execute(
                "SELECT series_id, source_order, manifest_sha256, rows, first_us, last_us "
                "FROM revisions ORDER BY source_order"
            ).fetchall(),
            "active": db.execute(
                "SELECT series_id, source_order FROM active JOIN revisions "
                "USING(series_id, revision_id) ORDER BY series_id"
            ).fetchall(),
        }


@pytest.fixture
def inbox(tmp_path):
    path = tmp_path / "mt5"
    path.mkdir()
    return path


@pytest.fixture
def service(tmp_path, inbox):
    store = Store(tmp_path / "owner")
    value = FxM1Import(store, inbox)
    try:
        yield value
    finally:
        value.close()
        store.close()


def ids(service, *names):
    found = {f["name"]: f["file_id"] for f in service.listing()["files"]}
    return [found[name] for name in names]


def imported(service, key, *paths, server=DEMO):
    service.start(key, server, ids(service, *(p.name for p in paths)))
    service.thread.join(30)
    assert not service.thread.is_alive()
    return service.current()


def reasons(service):
    return {f["name"]: f["reason"] for f in service.listing()["files"]}


def test_several_files_store_exactly_what_the_command_stores(service, inbox, tmp_path):
    later = export(inbox, NEXT)
    first = export(inbox)
    pound = export(inbox, symbol="GBPUSD")
    job = imported(service, "one", later, pound, first)
    assert job["state"] == "finished"
    # One by one, by the first date, whatever order they were asked in.
    assert [f["name"] for f in job["files"]] == [first.name, pound.name, later.name]
    assert [f["state"] for f in job["files"]] == ["imported"] * 3
    assert [f["result"]["added_rows"] for f in job["files"]] == [60] * 3
    command = tmp_path / "command"
    for path, symbol in ((first, "EURUSD"), (pound, "GBPUSD"), (later, "EURUSD")):
        fx_m1.ingest(command, path, fx_m1.Profile.mt5(symbol, DEMO))
    assert stored(service.root) == stored(command)
    assert fx_m1.verify(service.root)["pass"] is True
    assert not list(service.staging.iterdir())


def test_a_refused_file_leaves_no_bar_and_does_not_stop_the_others(service, inbox):
    imported(service, "zero", export(inbox, skip={30}))
    # Its first minute is new and the second one has another price: neither may stay.
    start = WEEK + timedelta(minutes=30)
    conflict = write(inbox, named(start, 20), csv(start, 20, offset=5))
    closed = export(inbox, datetime(2025, 1, 11, 12), 3)
    broken = write(
        inbox,
        named(NEXT, 9),
        csv(NEXT, 9).replace(b"1.03504", b"1.0350x", 1),
    )
    alien = write(inbox, named(NEXT, 10), b"Date,Open\n1,2\n")
    last = export(inbox, NEXT + timedelta(days=1))
    before = stored(service.root)
    job = imported(service, "one", conflict, closed, broken, alien, last)
    found = {f["name"]: f for f in job["files"]}
    assert job["state"] == "finished"
    assert found[last.name]["state"] == "imported"
    errors = {name: f["error"] for name, f in found.items() if f["state"] == "failed"}
    assert errors == {
        conflict.name: {"code": "fx_m1_conflict", "row": None, "time_us": None},
        closed.name: {
            "code": "fx_m1_quotes_in_closed_session",
            "row": None,
            "time_us": str(us(2025, 1, 11, 10)),
        },
        broken.name: {"code": "mt5_row_invalid", "row": 2, "time_us": None},
        alien.name: {"code": "mt5_header_mismatch", "row": None, "time_us": None},
    }
    after = stored(service.root)
    assert after["bars"][:59] == before["bars"] and len(after["bars"]) == 119
    assert len(after["sources"]) == len(after["revisions"]) == 2


def test_the_same_file_again_changes_nothing(service, inbox):
    path = export(inbox)
    assert service.listing()["files"][0]["loaded"] == []
    imported(service, "one", path)
    before = stored(service.root)
    [listed] = service.listing()["files"]
    assert listed["loaded"] == [DEMO]
    [again] = imported(service, "two", path)["files"]
    assert again["state"] == "unchanged" and again["error"] is None
    assert stored(service.root) == before
    # What was loaded is known after a restart, although the job is not.
    fresh = FxM1Import(service.store, inbox)
    assert fresh.current() is None
    assert fresh.listing()["files"] == [listed]


def test_the_list_names_every_csv_and_why_it_cannot_be_imported(service, inbox, monkeypatch):
    good = export(inbox)
    write(inbox, "notes.txt", b"x")
    (inbox / "folder.csv").mkdir()
    write(inbox / "deeper", good.name, good.read_bytes())
    for name in ("report.csv", "EURUSD_M5_202501060000_202501060059.csv"):
        write(inbox, name, b"x")
    for name in (named(WEEK, 60, "XAUUSD"), named(WEEK, 60, "EURUSD.r")):
        write(inbox, name, b"x")
    write(inbox, "EURUSD_M1_202513060000_202501060059.csv", b"x")
    big = write(inbox, named(WEEK, 90), csv(WEEK, 90))
    monkeypatch.setattr(fx_m1, "MAX_FILE", good.stat().st_size)
    assert reasons(service) == {
        good.name: None,
        "report.csv": "name",
        "EURUSD_M5_202501060000_202501060059.csv": "name",
        "EURUSD_M1_202513060000_202501060059.csv": "name",
        named(WEEK, 60, "XAUUSD"): "symbol",
        named(WEEK, 60, "EURUSD.r"): "symbol",
        big.name: "size",
    }
    listed = next(f for f in service.listing()["files"] if f["reason"] is None)
    assert (listed["symbol"], listed["start"], listed["end"]) == (
        "EURUSD",
        "2025-01-06T00:00",
        "2025-01-06T00:59",
    )
    assert all(f["file_id"] is None for f in service.listing()["files"] if f["reason"])


def test_links_are_shown_and_never_read(service, inbox, tmp_path):
    outside = write(tmp_path / "outside", "private.csv", csv(WEEK, 60))
    hard = inbox / named(WEEK, 60)
    os.link(outside, hard)
    expected = {hard.name: "link"}
    try:
        soft = inbox / named(NEXT, 60)
        soft.symlink_to(outside)
        expected[soft.name] = "link"
    except OSError:  # Windows without the right to make links.
        pass
    assert reasons(service) == expected


def test_a_file_changed_after_the_list_is_refused(service, inbox, monkeypatch):
    path, other = export(inbox), export(inbox, NEXT)
    chosen, listed = ids(service, path.name, other.name), service.entries()
    write(inbox, path.name, csv(WEEK, 60, offset=1) + b"\n")
    with pytest.raises(StorageError, match="mt5_files_changed"):
        service.start("one", DEMO, chosen)
    assert service.current() is None and not service.root.exists()
    # Even when size and time stamps hide the change, the bytes are checked once more.
    monkeypatch.setattr(service, "entries", lambda: listed)
    service.start("two", DEMO, chosen)
    service.thread.join(30)
    states = [(f["state"], f["error"] and f["error"]["code"]) for f in service.current()["files"]]
    assert states == [("failed", "mt5_file_changed"), ("imported", None)]


@pytest.mark.parametrize("change", ["bytes", "gone", "link"])
def test_a_file_replaced_during_the_job_is_not_read(service, inbox, tmp_path, monkeypatch, change):
    first, second = export(inbox), export(inbox, NEXT)
    outside = write(tmp_path / "outside", "private.csv", second.read_bytes())
    original = fx_m1.ingest

    def ingest(root, file, profile):
        assert file.parent == service.staging
        if first.exists():
            first.unlink()
            second.unlink()
            if change == "bytes":
                second.write_bytes(csv(NEXT, 60, offset=1))
            elif change == "link":
                os.link(outside, second)
        return original(root, file, profile)

    monkeypatch.setattr(fx_m1, "ingest", ingest)
    job = imported(service, "one", first, second)
    assert [f["state"] for f in job["files"]] == ["imported", "failed"]
    assert job["files"][1]["error"]["code"] == "mt5_file_changed"
    assert len(stored(service.root)["bars"]) == 60


def test_one_job_at_a_time_and_cancel_between_files(service, inbox, monkeypatch):
    paths = [export(inbox, WEEK + timedelta(days=day)) for day in range(3)]
    chosen = ids(service, *(p.name for p in paths))
    entered, release, original = threading.Event(), threading.Event(), fx_m1.ingest

    def ingest(*args):
        entered.set()
        assert release.wait(30)
        return original(*args)

    monkeypatch.setattr(fx_m1, "ingest", ingest)
    job = service.start("one", DEMO, chosen)
    try:
        assert entered.wait(30)
        assert service.start("one", DEMO, chosen)["job_id"] == job["job_id"]
        with pytest.raises(StorageError, match="idempotency_conflict"):
            service.start("one", DEMO, chosen[:1])
        with pytest.raises(StorageError, match="job_busy"):
            service.start("two", DEMO, chosen)
        with pytest.raises(StorageError, match="not_found"):
            service.cancel("other")
        assert service.cancel(job["job_id"])["state"] == "cancel_requested"
    finally:
        release.set()
        service.thread.join(30)
    done = service.current()
    assert done["state"] == "cancelled"
    assert [f["state"] for f in done["files"]] == ["imported", "cancelled", "cancelled"]
    # A finished job is not cancelled later, and the next one starts afresh.
    assert service.cancel(job["job_id"])["state"] == "cancelled"
    rest = imported(service, "two", *paths[1:])
    assert [f["state"] for f in rest["files"]] == ["imported"] * 2


def test_another_server_is_its_own_series(service, inbox, monkeypatch):
    profile = fx_m1.Server("Europe/Athens", "market", False, "tests")
    monkeypatch.setitem(fx_m1.SERVERS, OTHER, profile)
    path = export(inbox)
    assert service.listing()["servers"] == [DEMO, OTHER]
    [done] = imported(service, "one", path, server=OTHER)["files"]
    assert done["result"]["series_id"] == fx_m1.Profile.mt5("EURUSD", OTHER).series_id
    assert service.listing()["files"][0]["loaded"] == [OTHER]


@pytest.mark.parametrize(
    "name,start,reserved",
    [
        (named(datetime(2025, 12, 31, 12), 60), datetime(2025, 12, 31, 12), False),
        (named(datetime(2026, 1, 2, 12), 60), datetime(2026, 1, 2, 12), True),
        ("EURUSD_M1_202501020900_202601022000.csv", WEEK, True),
        # Renamed by hand: the rows still belong to the reserved year.
        (named(WEEK, 60), datetime(2026, 1, 2, 12), True),
    ],
)
def test_a_file_of_the_reserved_year_is_marked(service, inbox, name, start, reserved):
    path = write(inbox, name, csv(start, 60))
    assert service.listing()["files"][0]["reserved"] is reserved
    # It is only marked: importing it stays possible.
    assert imported(service, "one", path)["files"][0]["state"] == "imported"


def test_an_unexpected_or_storage_failure_ends_the_job_without_a_path(service, inbox, monkeypatch):
    paths = [export(inbox, WEEK + timedelta(days=day)) for day in range(4)]
    failures = iter(
        (
            PermissionError(13, "denied", str(inbox)),
            sqlite3.OperationalError("database or disk is full"),
            RuntimeError(str(inbox)),
            ValueError(f"unexpected {inbox}"),
        )
    )

    def ingest(*args):
        raise next(failures)

    monkeypatch.setattr(fx_m1, "ingest", ingest)
    job = imported(service, "one", *paths)
    assert job["state"] == "finished"
    assert [f["error"]["code"] for f in job["files"]] == [
        "fx_m1_store_unavailable",
        "fx_m1_store_unavailable",
        "internal_error",
        "internal_error",
    ]
    assert str(inbox) not in str(job) and not list(service.staging.iterdir())


def test_a_calculation_keeps_its_revision_while_files_are_imported(
    hypothesis_input, inbox, tmp_path, monkeypatch
):
    """The import runs in the middle of the calculation, between two of its reads."""
    store, req = hypothesis_input
    root = store.root / "fx-m1"
    known = stored(root)["sources"]
    service = FxM1Import(store, inbox)

    def calculated(name):
        out = tmp_path / name
        out.mkdir()
        compute(root, req, out)
        return [(out / file).read_bytes() for file in ("result.json", "events.jsonl")]

    alone, original = calculated("alone"), fx_m1.Reader.completed

    def completed(reader, *args, **options):
        if service.job is None:
            # Another day of the very series the calculation is reading.
            job = imported(service, "one", export(inbox, datetime(2025, 3, 20)))
            assert job["files"][0]["state"] == "imported"
        return original(reader, *args, **options)

    monkeypatch.setattr(fx_m1.Reader, "completed", completed)
    try:
        assert calculated("during") == alone
    finally:
        service.close()
    assert len(stored(root)["sources"]) == len(known) + 1
    with fx_m1.reader(root) as reader:
        [series] = reader.series()
        assert series["series_id"] == req.series_id
        assert series["revision_id"] != req.revision_id


def test_reading_goes_on_while_files_are_imported(service, inbox):
    """No reader waits for the import, sees half of a file or loses its revision."""
    paths = [export(inbox, WEEK + timedelta(days=day), 600) for day in range(5)]
    imported(service, "zero", paths[0])
    chosen = ids(service, *(p.name for p in paths[1:]))
    service.start("one", DEMO, chosen)
    seen = set()
    while True:
        alive = service.thread.is_alive()
        with fx_m1.reader(service.root) as reader:
            [series] = reader.series()
            revision = reader.revision(series["series_id"], series["revision_id"])
            reader.check_manifest(revision)
            seen.add(revision.rows)
        if not alive:
            break
    assert seen <= {600, 1200, 1800, 2400, 3000} and 3000 in seen


def test_http_boundary(tmp_path, inbox, monkeypatch):
    path = export(inbox)
    monkeypatch.setenv("LIQVA_MT5_INBOX", str(inbox))
    app = create_app(tmp_path / "owner", [], TOKEN)
    with TestClient(app, base_url=ORIGIN) as http:
        assert http.get(BASE + "/files").status_code == 401
        headers = login(http)
        listed = http.get(BASE + "/files")
        assert listed.status_code == 200, listed.text
        assert "mt5" not in listed.text and str(tmp_path) not in listed.text
        data = listed.json()["data"]
        assert data["folder"] == "ready" and data["servers"] == [DEMO]
        assert http.get(BASE + "/job").json()["data"] == {"job": None}
        file_id = data["files"][0]["file_id"]
        good = {"server": DEMO, "file_ids": [file_id]}

        def post(body, **extra):
            return http.post(
                BASE + "/jobs", json=body, headers={**headers, "Idempotency-Key": "one", **extra}
            )

        for bad in (
            {**good, "path": str(path)},
            {**good, "server": "Unknown"},
            {**good, "file_ids": []},
            {**good, "file_ids": [file_id, file_id]},
            {**good, "file_ids": [path.name]},
            {**good, "file_ids": ["../" + path.name]},
            {**good, "file_ids": [str(path)]},
        ):
            assert post(bad).status_code == 422
        assert post(good, **{"X-CSRF-Token": "x"}).status_code == 403
        unknown = post({**good, "file_ids": ["0" * 64]})
        assert unknown.status_code == 409
        assert unknown.json()["error"]["code"] == "mt5_files_changed"
        # The heavy slot belongs to calculations: an import neither waits for it nor takes it.
        app.state.store.heavy.acquire()
        try:
            started = post(good)
            assert started.status_code == 202, started.text
            app.state.fx_m1_import.thread.join(30)
        finally:
            app.state.store.heavy.release()
        job = http.get(BASE + "/job").json()["data"]["job"]
        assert job["state"] == "finished" and job["files"][0]["state"] == "imported"
        url = f"{BASE}/jobs/{job['job_id']}/cancel"
        assert http.post(url, json={}, headers=headers).json()["data"]["job"] == job
        # The year reaches the form of hypotheses through its own list of years.
        years = http.get("/api/v2/research/hypotheses/years").json()["data"]["series"]
        assert [y["year"] for y in years[0]["years"]] == [2025]


@pytest.mark.parametrize("value,folder", [(None, "unconfigured"), ("relative", "unavailable")])
def test_without_a_folder_the_list_says_why(tmp_path, value, folder):
    store = Store(tmp_path / "owner")
    service = FxM1Import(store, value and fx_m1_import.Path(value))
    try:
        listing = service.listing()
        assert (listing["folder"], listing["files"]) == (folder, [])
        with pytest.raises(StorageError, match="mt5_inbox_" + folder):
            service.start("one", DEMO, ["0" * 64])
    finally:
        service.close()
        store.close()
