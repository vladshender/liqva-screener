"""Synthetic source fixtures; expected facts come from literal integer/Decimal oracles."""

from dataclasses import replace
from datetime import date
from decimal import Decimal, localcontext
import hashlib
import json
from pathlib import Path
import subprocess
import sys
import zipfile

import duckdb
import pytest

from liqva.crypto_ingest import (
    HEADERS,
    SCHEMA,
    ArchiveSource,
    Control,
    connect,
    day_us,
    events,
    ingest,
    snapshot,
    writer_root,
    verify,
)
from liqva.domain.v2 import MarketType
from liqva.storage import Limits, file_hash

ID = "90071992547409931234567890123456789012"
FIRST = "99071992547409931234567890123456789010"
LAST = "99071992547409931234567890123456789012"


def row(
    day: str = "2025-01-01",
    *,
    market: MarketType = MarketType.SPOT,
    event_id: str = ID,
    price: str = "123.00000001",
    qty: str = "0.12345678",
    maker: str = "false",
    offset: int = 7,
) -> str:
    value = day_us(date.fromisoformat(day)) + offset * 1000
    timestamp = value if market == MarketType.SPOT and day >= "2025-01-01" else value // 1000
    fields = [event_id, price, qty, FIRST, LAST, str(timestamp), maker]
    if market == MarketType.SPOT:
        fields.append("True")
    return ",".join(fields)


def source(
    tmp: Path,
    lines: list[str],
    *,
    symbol: str = "BTCUSDT",
    market: MarketType = MarketType.SPOT,
    period: str = "2025-01-01",
    variant: str = "no-header",
    name: str = "source",
    member: str = "trades.csv",
) -> ArchiveSource:
    inbox = tmp / "inbox"
    inbox.mkdir(exist_ok=True)
    path = inbox / (name + ".zip")
    body = "\n".join(lines) + ("\n" if lines else "")
    if variant == "header":
        body = ",".join(HEADERS[market]) + "\n" + body
    with zipfile.ZipFile(path, "w") as archive:
        archive.writestr(member, body)
    return ArchiveSource(inbox, path.name, file_hash(path), symbol, market, period, variant)


def active(root: Path, item: ArchiveSource, revision: str | None = None) -> dict:
    db = connect(root)
    try:
        return snapshot(db, item.series.id, revision)
    finally:
        db.close()


def read(root: Path, manifest: dict) -> list[tuple]:
    paths = [str(root / p["path"]) for _, p in sorted(manifest["partitions"].items())]
    with duckdb.connect() as db:
        return db.execute(
            "SELECT source_event_id,trade_time_us,price,qty_base,buyer_is_maker,"
            "first_trade_id,last_trade_id FROM read_parquet(?) "
            "ORDER BY trade_time_us,source_event_id",
            [paths],
        ).fetchall()


@pytest.mark.parametrize("market", [MarketType.SPOT, MarketType.PERP])
@pytest.mark.parametrize("symbol", ["BTCUSDT", "ETHUSDT", "SOLUSDT"])
def test_six_identities_exact_oracle_and_zstd(
    tmp_path: Path, market: MarketType, symbol: str
) -> None:
    item = source(
        tmp_path,
        [
            row(market=market),
            row(market=market, event_id="2", maker="true", price="124.25", qty="0.2"),
        ],
        market=market,
        symbol=symbol,
        variant="header",
    )
    root = tmp_path / "out"
    result = ingest(item, root, limits=Limits(batch_rows=1))
    manifest = active(root, item)
    assert manifest["revision_id"] == result["revision_id"]
    facts = read(root, manifest)
    # Constants are independent of parser/writer/time helpers.
    assert facts == [
        (
            Decimal(2),
            1735689600007000,
            Decimal("124.25000000"),
            Decimal("0.20000000"),
            True,
            Decimal(FIRST),
            Decimal(LAST),
        ),
        (
            Decimal(ID),
            1735689600007000,
            Decimal("123.00000001"),
            Decimal("0.12345678"),
            False,
            Decimal(FIRST),
            Decimal(LAST),
        ),
    ]
    with localcontext() as context:
        context.prec = 100
        assert sum(f[3] for f in facts) == Decimal("0.32345678")
        assert sum(f[2] * f[3] for f in facts) == Decimal("40.0351839412345678")
        assert sum((-1 if f[4] else 1) * f[3] for f in facts) == Decimal("-0.07654322")
    assert len(facts) == 2  # two aggregates, never 6 raw executions from ID ranges
    part = manifest["partitions"]["2025-01-01"]
    assert part["coverage"] == "unknown"
    assert manifest["coverage"] == "unknown"
    with duckdb.connect() as db:
        path = str(root / part["path"])
        assert {
            r[0]: r[1]
            for r in db.execute("DESCRIBE SELECT * FROM read_parquet(?)", [path]).fetchall()
        } == SCHEMA
        assert db.execute(
            "SELECT DISTINCT compression FROM parquet_metadata(?)", [path]
        ).fetchall() == [("ZSTD",)]
        provenance = db.execute(
            "SELECT original_timestamp,original_precision,source_hash,"
            "source_ordinal FROM read_parquet(?) ORDER BY source_ordinal",
            [path],
        ).fetchall()
        assert provenance[0] == (
            1735689600007000 if market == MarketType.SPOT else 1735689600007,
            "us" if market == MarketType.SPOT else "ms",
            item.sha256,
            2,
        )


def test_all_six_series_share_ids_without_collision(tmp_path: Path) -> None:
    root = tmp_path / "out"
    ids = set()
    for symbol in ("BTCUSDT", "ETHUSDT", "SOLUSDT"):
        for market in (MarketType.SPOT, MarketType.PERP):
            item = source(tmp_path, [row(market=market)], symbol=symbol, market=market)
            ingest(item, root)
            ids.add(item.series.id)
            assert len(read(root, active(root, item))) == 1
    assert len(ids) == 6
    db = connect(root)
    assert db.execute("SELECT count(*) FROM series").fetchone() == (6,)
    db.close()


@pytest.mark.parametrize("market", [MarketType.SPOT, MarketType.PERP])
@pytest.mark.parametrize("symbol", ["BTCUSDT", "ETHUSDT", "SOLUSDT"])
def test_daily_monthly_order_batch_equivalence_overlap_and_retention(
    tmp_path: Path, market: MarketType, symbol: str
) -> None:
    root, other = tmp_path / "out", tmp_path / "other"
    a = row(market=market)
    b = row("2025-01-02", market=market, event_id="2", maker="true")
    c = row("2025-01-05", market=market, event_id="3")
    daily = source(tmp_path, [a], market=market, symbol=symbol)
    initial = ingest(daily, root)
    old = active(root, daily)
    month = source(
        tmp_path,
        [b, a, b],
        market=market,
        symbol=symbol,
        period="2025-01",
        variant="header",
        name="month",
    )
    ingest(month, root, limits=Limits(batch_rows=1))
    merged = active(root, month)
    assert merged["partitions"]["2025-01-01"] == old["partitions"]["2025-01-01"]
    assert set(merged["partitions"]) == {"2025-01-01", "2025-01-02"}
    assert merged["unobserved_days"] == "unknown-not-zero"
    assert len(read(root, merged)) == 2
    assert read(root, active(root, daily, initial["revision_id"])) == read(root, old)
    shuffled = source(
        tmp_path, [a, b], market=market, symbol=symbol, period="2025-01", name="ordered"
    )
    ingest(shuffled, other, limits=Limits(batch_rows=50))
    assert read(root, merged) == read(other, active(other, shuffled))
    assert {d: p["semantic_sha256"] for d, p in merged["partitions"].items()} == {
        d: p["semantic_sha256"] for d, p in active(other, shuffled)["partitions"].items()
    }
    before = active(root, month)
    hashes = {p["path"]: file_hash(root / p["path"]) for p in before["partitions"].values()}
    assert ingest(month, root)["noop"] is True
    assert active(root, month) == before
    added = source(tmp_path, [c], market=market, symbol=symbol, period="2025-01-05", name="third")
    ingest(added, root)
    assert len(read(root, active(root, added))) == 3
    assert all(file_hash(root / path) == sha for path, sha in hashes.items())


@pytest.mark.parametrize(
    "day,market,expected",
    [
        ("2024-12-31", MarketType.SPOT, (1735603200007, "ms", 1735603200007000)),
        ("2025-01-01", MarketType.SPOT, (1735689600007000, "us", 1735689600007000)),
        ("2025-01-01", MarketType.PERP, (1735689600007, "ms", 1735689600007000)),
    ],
)
def test_explicit_time_profiles(
    tmp_path: Path, day: str, market: MarketType, expected: tuple
) -> None:
    item = source(tmp_path, [row(day, market=market)], market=market, period=day)
    with (item.root / item.file).open("rb") as handle:
        event = next(events(handle, item, Control()))
    assert (
        int(event.timestamp.original),
        event.timestamp.unit,
        event.timestamp.time_us,
    ) == expected


@pytest.mark.parametrize(
    "index,value",
    [
        (0, str(10**38)),
        (0, "9007199254740993.0"),
        (1, "1.000000001"),
        (1, "1e2"),
        (1, "0"),
        (1, "1000000000000000000000000000000"),
        (2, "-1"),
        (2, "0.000000001"),
        (3, str(10**38)),
        (4, "1"),
        (5, "1735689600007"),
        (5, "4102444800000000"),
        (6, "unknown"),
        (7, "TRUE"),
    ],
)
def test_exact_schema_rejections_no_publication(tmp_path: Path, index: int, value: str) -> None:
    fields = row().split(",")
    fields[index] = value
    item = source(tmp_path, [",".join(fields)])
    root = tmp_path / "out"
    with pytest.raises(ValueError):
        ingest(item, root)
    assert active(root, item)["partitions"] == {}
    assert not list(root.glob("revision-*"))


def test_conflicts_preserve_all_prior_days_and_revision(tmp_path: Path) -> None:
    root = tmp_path / "out"
    good = source(tmp_path, [row(), row("2025-01-02", event_id="2")], period="2025-01")
    ingest(good, root)
    before = active(root, good)
    for lines in (
        [row(price="999"), row("2025-01-03", event_id="3")],
        [row("2025-01-04")],
        [row(event_id="4"), row(event_id="4", qty="0.5")],
    ):
        bad = source(tmp_path, list(lines), period="2025-01", name="bad")
        with pytest.raises(ValueError, match="event_fact_conflict"):
            ingest(bad, root)
        assert active(root, good) == before
    assert len(read(root, before)) == 2


@pytest.mark.parametrize(
    "checkpoint", ["batch", "parsed", "day_staged", "validated", "renamed", "transaction"]
)
@pytest.mark.parametrize("cancel", [False, True])
def test_failure_and_cancel_at_publication_checkpoints(
    tmp_path: Path, checkpoint: str, cancel: bool
) -> None:
    root = tmp_path / "out"
    initial = source(tmp_path, [row()])
    ingest(initial, root)
    before = active(root, initial)
    incoming = source(
        tmp_path,
        [row("2025-01-02", event_id="2"), row("2025-01-03", event_id="3")],
        period="2025-01",
        name="month",
    )
    control = Control()

    def hook(point: str) -> None:
        if point == checkpoint:
            if cancel:
                control.cancel()
            else:
                raise OSError("injected disk refusal/interruption")

    with pytest.raises((OSError, ValueError), match="injected|ingest_cancelled"):
        ingest(incoming, root, control=control, limits=Limits(batch_rows=1), hook=hook)
    assert active(root, initial) == before
    assert read(root, before)[0][0] == Decimal(ID)
    assert not list(root.glob("stage-*"))
    db = connect(root)
    assert db.execute("SELECT state FROM jobs ORDER BY rowid DESC LIMIT 1").fetchone() == (
        "cancelled" if cancel else "failed",
    )
    assert db.execute("SELECT count(*) FROM revisions").fetchone() == (1,)
    db.close()
    # All native/file handles and writer ownership released after actual synchronous exit.
    assert ingest(incoming, root)["noop"] is False


def test_disk_checksum_and_v1_root_refusal_without_mutation(tmp_path: Path) -> None:
    item = source(tmp_path, [row()])
    with pytest.raises(ValueError, match="source_checksum_mismatch"):
        ingest(replace(item, sha256="0" * 64), tmp_path / "never-created")
    assert not (tmp_path / "never-created").exists()
    root = tmp_path / "v1"
    root.mkdir()
    (root / "control.sqlite3").write_bytes(b"sentinel: must never be opened as SQLite")
    (root / "original.csv").write_text("unrelated user data", encoding="utf-8")
    before = {p.name: p.read_bytes() for p in root.iterdir()}
    with pytest.raises(ValueError, match="explicit_new_v2_root_required"):
        ingest(item, root)
    assert {p.name: p.read_bytes() for p in root.iterdir()} == before
    with pytest.raises(ValueError, match="disk_capacity"):
        ingest(item, tmp_path / "small", limits=Limits(cap_bytes=10))
    with pytest.raises(ValueError, match="disk_free_floor"):
        ingest(item, tmp_path / "floor", limits=Limits(free_floor=10**30))
    with pytest.raises(ValueError, match="source_output_roots_must_be_separate"):
        ingest(item, item.root / "output")


@pytest.mark.parametrize("member", ["../x.csv", "dir/x.csv", "C:x.csv", "x\\y.csv"])
def test_zip_containment(tmp_path: Path, member: str) -> None:
    item = source(tmp_path, [row()], member=member)
    with pytest.raises(ValueError, match="unsafe_zip_member"):
        ingest(item, tmp_path / "out")
    assert not (tmp_path / "out").exists()


def test_header_variants_empty_and_range_rejected(tmp_path: Path) -> None:
    item = source(tmp_path, [row()], variant="header")
    with pytest.raises(ValueError):
        ingest(replace(item, variant="no-header"), tmp_path / "out")
    item = source(tmp_path, [row()])
    with pytest.raises(ValueError, match="source_header_mismatch"):
        ingest(replace(item, variant="header"), tmp_path / "out")
    with pytest.raises(ValueError, match="timestamp_outside_source_range"):
        ingest(replace(item, period="2025-01-02"), tmp_path / "out")
    with pytest.raises(ValueError, match="unsupported_source_profile"):
        replace(item, profile="inferred")
    empty = source(tmp_path, [], variant="header", name="empty")
    with pytest.raises(ValueError, match="empty_source_coverage_unknown"):
        ingest(empty, tmp_path / "out")


@pytest.mark.parametrize("checkpoint", ["day_staged", "renamed", "transaction"])
def test_actual_process_exit_and_recovery(tmp_path: Path, checkpoint: str) -> None:
    item = source(tmp_path, [row()])
    root = tmp_path / "out"
    ingest(item, root)
    before = active(root, item)
    incoming = source(
        tmp_path,
        [row("2025-01-02", event_id="2"), row("2025-01-03", event_id="3")],
        name="month",
        period="2025-01",
    )
    script = """
import os, sys
from pathlib import Path
from liqva.crypto_ingest import ArchiveSource, ingest
from liqva.domain.v2 import MarketType
item = ArchiveSource(Path(sys.argv[1]), sys.argv[2], sys.argv[3], 'BTCUSDT',
                     MarketType.SPOT, '2025-01', 'no-header')
def stop(point):
    if point == sys.argv[5]: os._exit(73)
ingest(item, Path(sys.argv[4]), hook=stop)
"""
    # pytest's pythonpath setting is not inherited by children.
    import os

    env = {**os.environ, "PYTHONPATH": str(Path(__file__).resolve().parents[2] / "backend")}
    result = subprocess.run(
        [
            sys.executable,
            "-B",
            "-c",
            script,
            str(incoming.root),
            incoming.file,
            incoming.sha256,
            str(root),
            checkpoint,
        ],
        env=env,
        timeout=30,
    )
    assert result.returncode == 73
    assert active(root, item) == before
    db = connect(root)
    assert db.execute("SELECT state FROM jobs ORDER BY rowid DESC LIMIT 1").fetchone() == (
        "interrupted",
    )
    db.close()
    ingest(incoming, root)
    assert len(read(root, active(root, item))) == 3


def test_cross_process_writer_lock(tmp_path: Path) -> None:
    import os

    item = source(tmp_path, [row()])
    root = tmp_path / "out"
    ingest(item, root)
    env = {**os.environ, "PYTHONPATH": str(Path(__file__).resolve().parents[2] / "backend")}
    script = """
import sys
from pathlib import Path
from liqva.crypto_ingest import writer_root
try:
    with writer_root(Path(sys.argv[1])):
        raise RuntimeError('second process acquired writer ownership')
except ValueError as error:
    assert str(error) == 'writer_busy'
    print('writer_busy')
"""
    with writer_root(root):
        child = subprocess.run(
            [sys.executable, "-B", "-c", script, str(root)],
            env=env,
            capture_output=True,
            text=True,
            timeout=15,
        )
        assert child.returncode == 0, child.stderr
        assert child.stdout.strip() == "writer_busy"
        with pytest.raises(ValueError, match="writer_busy"):
            ingest(item, root)


def test_semantic_digest_independent_literal_wire(tmp_path: Path) -> None:
    item = source(tmp_path, [row()])
    root = tmp_path / "out"
    ingest(item, root)
    literal = [ID, 1735689600007000, "123.00000001", "0.12345678", False, FIRST, LAST]
    expected = hashlib.sha256(
        (json.dumps(literal, separators=(",", ":")) + "\n").encode()
    ).hexdigest()
    assert active(root, item)["partitions"]["2025-01-01"]["semantic_sha256"] == expected


def test_verifier_cli_and_corruption_no_active_fallback(tmp_path: Path) -> None:
    import os

    item = source(tmp_path, [row()])
    root = tmp_path / "out"
    env = {**os.environ, "PYTHONPATH": str(Path(__file__).resolve().parents[2] / "backend")}
    command = [sys.executable, "-B", "-m", "liqva.crypto_ingest"]
    result = subprocess.run(
        command
        + [
            "ingest",
            "--source-root",
            str(item.root),
            "--file",
            item.file,
            "--sha256",
            item.sha256,
            "--symbol",
            item.symbol,
            "--market",
            item.market.value,
            "--period",
            item.period,
            "--variant",
            item.variant,
            "--output-root",
            str(root),
        ],
        env=env,
        text=True,
        capture_output=True,
        timeout=30,
    )
    assert result.returncode == 0, result.stderr
    delivered = json.loads(result.stdout)
    manifest = verify(root, item.series.id, delivered["revision_id"])
    check = subprocess.run(
        command
        + [
            "verify",
            "--root",
            str(root),
            "--series-id",
            item.series.id,
            "--revision",
            delivered["revision_id"],
        ],
        env=env,
        text=True,
        capture_output=True,
        timeout=30,
    )
    assert check.returncode == 0, check.stderr
    assert json.loads(check.stdout)["verified_revision"] == delivered["revision_id"]
    with pytest.raises(ValueError, match="revision_unavailable"):
        verify(root, item.series.id, "missing")
    part = manifest["partitions"]["2025-01-01"]
    path = root / part["path"]
    path.write_bytes(path.read_bytes()[:-8] + b"corrupt!")
    with pytest.raises(ValueError, match="artifact_corrupt"):
        verify(root, item.series.id)
    with pytest.raises(ValueError, match="prior_artifact_corrupt"):
        ingest(item, root)
    assert active(root, item) == manifest


def test_crc_line_caps_and_row_caps(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    import liqva.crypto_ingest as module

    item = source(tmp_path, [row(), row(event_id="2")])
    with monkeypatch.context() as patch:
        patch.setattr(module, "MAX_ROWS", 1)
        with pytest.raises(ValueError, match="source_row_limit"):
            ingest(item, tmp_path / "out")
    with monkeypatch.context() as patch:
        patch.setattr(module, "MAX_LINE", 32)
        with pytest.raises(ValueError, match="decompressed_byte_limit"):
            ingest(item, tmp_path / "out")
    path = item.root / item.file
    raw = bytearray(path.read_bytes())
    # Stored ZIP: flip a payload byte, retain advertised CRC; expected outer hash matches new bytes.
    offset = raw.index(b"123.00000001")
    raw[offset] = ord("9")
    path.write_bytes(raw)
    with pytest.raises(zipfile.BadZipFile, match="CRC"):
        ingest(replace(item, sha256=file_hash(path)), tmp_path / "out")
    assert active(tmp_path / "out", item)["partitions"] == {}


def test_product_overflow_and_low_ambient_decimal_context(tmp_path: Path) -> None:
    bad = source(tmp_path, [row(price="100000000000000000000", qty="100000000000000000000")])
    with pytest.raises(ValueError, match="decimal_overflow"):
        ingest(bad, tmp_path / "out")
    good = source(tmp_path, [row()], name="good")
    with localcontext() as context:
        context.prec = 6
        ingest(good, tmp_path / "out")
        assert read(tmp_path / "out", active(tmp_path / "out", good))[0][2:4] == (
            Decimal("123.00000001"),
            Decimal("0.12345678"),
        )


def _day_lines(day: str, first: int, count: int) -> list[str]:
    return [row(day, event_id=str(first + k), offset=7 + k) for k in range(count)]


def _prior_reads(monkeypatch: pytest.MonkeyPatch) -> list[str]:
    """Records prior partitions that were fully hashed (and so scanned for conflicts)."""
    import liqva.crypto_ingest as module

    reads: list[str] = []
    original = module.hash_source

    def spy(handle, control, *limit):  # type: ignore[no-untyped-def]
        if not limit:  # The archive itself is hashed with an explicit ZIP limit.
            reads.append("/".join(Path(handle.name).parts[-2:]))
        return original(handle, control, *limit)

    monkeypatch.setattr(module, "hash_source", spy)
    return reads


def test_incremental_import_reads_only_conflict_candidates(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """E2-A/LQA-01: unrelated prior days are neither hashed nor scanned; ranges are exact."""
    root = tmp_path / "out"
    for index in range(4):
        day = f"2025-01-0{index + 1}"
        ingest(source(tmp_path, _day_lines(day, 1000 + index * 100, 5), period=day, name=day), root)
    reads = _prior_reads(monkeypatch)
    fifth = source(tmp_path, _day_lines("2025-01-05", 1400, 5), period="2025-01-05", name="fifth")
    ingest(fifth, root)
    assert reads == []
    manifest = active(root, fifth)
    assert len(manifest["partitions"]) == 5
    assert {frozenset(p) for p in manifest["partitions"].values()} == {
        frozenset({"path", "sha256", "semantic_sha256", "rows", "coverage", "reasons"})
    }
    # Same day re-import (new event) reads exactly that day's partition.
    extra = source(tmp_path, _day_lines("2025-01-03", 1250, 1), period="2025-01-03", name="extra")
    ingest(extra, root)
    assert reads == [manifest["partitions"]["2025-01-03"]["path"]]
    # An ID inside another day's range is a candidate there: a changed payload still conflicts.
    reads.clear()
    before = active(root, extra)
    bad = source(
        tmp_path,
        [row("2025-01-06", event_id="1102", price="999.1")],
        period="2025-01-06",
        name="bad",
    )
    with pytest.raises(ValueError, match="event_fact_conflict"):
        ingest(bad, root)
    assert reads == [before["partitions"]["2025-01-02"]["path"]]
    assert active(root, extra) == before


def test_partitions_without_footer_bounds_are_always_candidates(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    import liqva.crypto_ingest as module

    root, other = tmp_path / "out", tmp_path / "other"
    days = [f"2025-01-0{i + 1}" for i in range(4)]
    items = [
        source(tmp_path, _day_lines(day, 1000 + i * 100, 3), period=day, name=day)
        for i, day in enumerate(days)
    ]
    for item in items[:3]:
        ingest(item, root)
        ingest(item, other)
    reads = _prior_reads(monkeypatch)
    ingest(items[3], root)
    assert reads == []
    monkeypatch.setattr(module, "footer_range", lambda db, root, part: None)
    ingest(items[3], other)
    assert len(reads) == 3
    assert read(root, active(root, items[3])) == read(other, active(other, items[3]))


def test_n_day_backfill_admits_only_candidate_rows(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Old admission (zip*12 + all prior rows*1024) rejects this backfill near day 7."""
    root, per_day = tmp_path / "out", 200
    limits = Limits(spill_bytes=1536 * 1024)
    reads = _prior_reads(monkeypatch)
    for index in range(10):
        day = f"2025-01-{index + 1:02d}"
        item = source(
            tmp_path, _day_lines(day, 10_000 + index * 1000, per_day), period=day, name=day
        )
        ingest(item, root, limits=limits)
    assert reads == []
    assert per_day * 9 * 1024 > limits.spill_bytes
    assert sum(int(p["rows"]) for p in active(root, item)["partitions"].values()) == per_day * 10


def test_every_admission_counts_the_live_root_including_metadata(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """LQA-R2-01: the job row's WAL frames grow the root after the first count; each
    admission must see the real total, not a cached one that stays under the cap."""
    import liqva.crypto_ingest as module

    root = tmp_path / "out"
    days = [f"2025-01-0{i + 1}" for i in range(3)]
    for i, day in enumerate(days):
        ingest(source(tmp_path, _day_lines(day, 1000 + i * 100, 3), period=day, name=day), root)
    seen: list[tuple[int, int]] = []
    original = module.admit

    def record(root_: Path, projected: int, limits: Limits, *, used: int | None = None) -> None:
        seen.append((used if used is not None else -1, module.tree_bytes(root_)))
        original(root_, projected, limits, used=used)
        # A concurrent historical-sync progress write grows its own ledger WAL in the same
        # root between admissions (delta review of LQA-R2-01).
        with open(root_ / "sync.sqlite3-wal", "ab") as wal:
            wal.write(b"\0" * 8240)

    monkeypatch.setattr(module, "admit", record)

    # Delta review 2: the sync WAL can also grow in the middle of the first count.
    def grow_after(name: str) -> None:
        inner = getattr(module, name)
        calls = [0]

        def walk(path: Path) -> int:
            size = inner(path)
            calls[0] += 1
            if calls[0] == 1 and path == root:
                with open(path / "sync.sqlite3-wal", "ab") as wal:
                    wal.write(b"\0" * 8240)
            return size

        monkeypatch.setattr(module, name, walk)

    for name in ("tree_bytes", "subtree_bytes"):
        grow_after(name)
    day = "2025-01-04"
    ingest(source(tmp_path, _day_lines(day, 2000, 3), period=day, name=day), root)
    assert len(seen) >= 3
    assert all(used == actual for used, actual in seen), seen


def test_footer_range_rejects_partially_unusable_statistics(tmp_path):
    """LQA-R2-02: one row group with stats that do not cast makes the bounds unknown."""
    import duckdb

    from liqva.crypto_ingest import footer_range

    db = duckdb.connect()
    db.execute("SET threads=1")
    for name, second in (("good", "'9'"), ("bad", "'n/a'")):
        target = (tmp_path / f"{name}.parquet").as_posix()
        db.execute(
            f"COPY (SELECT CASE WHEN i < 2048 THEN '7' ELSE {second} END AS source_event_id "
            f"FROM range(4096) r(i)) TO '{target}' (FORMAT parquet, ROW_GROUP_SIZE 2048)"
        )
        groups = db.execute(
            "SELECT stats_min_value, stats_max_value FROM parquet_metadata(?)", [target]
        ).fetchall()
        assert groups == [("7", "7"), (second.strip("'"),) * 2]  # Two row groups.
    assert footer_range(db, tmp_path, {"path": "good.parquet"}) == (7, 9)
    assert footer_range(db, tmp_path, {"path": "bad.parquet"}) is None


def test_root_byte_counts_partition_the_tree(tmp_path: Path) -> None:
    from liqva.crypto_ingest import metadata_bytes, subtree_bytes, tree_bytes

    (tmp_path / "rev" / "deep").mkdir(parents=True)
    (tmp_path / "rev" / "a.parquet").write_bytes(b"1" * 7)
    (tmp_path / "rev" / "deep" / "b.parquet").write_bytes(b"2" * 11)
    (tmp_path / "crypto-v2.sqlite3").write_bytes(b"3" * 13)
    (tmp_path / "sync.sqlite3-wal").write_bytes(b"4" * 17)
    assert subtree_bytes(tmp_path) == 18 and metadata_bytes(tmp_path) == 30
    assert subtree_bytes(tmp_path) + metadata_bytes(tmp_path) == tree_bytes(tmp_path)
