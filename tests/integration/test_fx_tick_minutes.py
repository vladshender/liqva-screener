import random
import sqlite3

import pytest

from liqva import fx_ticks
from test_fx_ticks import PROFILE, row, source, utc


def stored(db, seq):
    return db.execute(
        "SELECT minute,open,high,low,close,changes,spread FROM minute_bars "
        "WHERE seq=? ORDER BY minute",
        (seq,),
    ).fetchall()


def old_format(db):
    for table in ("minute_bars", "minute_sets", "minute_pending"):
        db.execute(f"DROP TABLE {table}")


def independent_minutes(facts, spans):
    # Use source membership and individual adjacent tick pairs, independently of the reader.
    covered = sorted({i for left, right in spans for i in range(left, right + 1)})
    minutes = {}
    for i in covered:
        ms, bid, ask = facts[i]
        minute = ms // 60000
        first, end = minute * 60000, (minute + 1) * 60000
        cursor = first
        for left, right in sorted(spans):
            if facts[left][0] <= cursor:
                cursor = max(cursor, facts[right][0] + 1)
        if cursor < end:
            continue
        joined = i > 0 and (
            any(left < i <= right for left, right in spans)
            or (i - 1 in covered and facts[i - 1][0] + 1 == ms)
        )
        changed = int(joined and bid != facts[i - 1][1])
        if minute not in minutes:
            minutes[minute] = [utc(10, minute), bid, bid, bid, bid, changed, ask - bid]
        else:
            bar = minutes[minute]
            bar[2] = max(bar[2], bid)
            bar[3] = min(bar[3], bid)
            bar[4] = bid
            bar[5] += changed
            bar[6] = min(bar[6], ask - bid)
    return [tuple(bar) for bar in minutes.values()]


def test_random_imports_match_independent_oracle_at_every_pin(tmp_path):
    rng = random.Random(61001)
    for case in range(300):
        root = tmp_path / str(case)
        # A join inside a minute, a hole inside a source, and disjoint source coverage.
        stamps = sorted(
            {
                0,
                240000,
                330001,
                330002,
                480000,
                600000,
                *[rng.randrange(1, 479999) for _ in range(30)],
            }
        )
        stamps = [ms for ms in stamps if ms // 60000 != 2]
        facts = [(ms, 100000 + rng.randrange(3), 100002 + rng.randrange(2)) for ms in stamps]
        facts[0] = (0, 100002, 100002)
        facts[1] = (facts[1][0], 100002, 100002)
        rows = [
            row(
                f"12:{ms // 60000:02}:{ms // 1000 % 60:02}.{ms % 1000:03}",
                f"1.{bid - 100000:05}",
                f"1.{ask - 100000:05}",
            )
            for ms, bid, ask in facts
        ]
        pivot = stamps.index(330001)
        spans = [(0, pivot), (pivot + 1, len(rows) - 2), (pivot - 2, len(rows) - 1)]
        # Publish adjacent pieces in both orders, then bridge and overlap them.
        if case % 2:
            spans[:2] = reversed(spans[:2])
        expected = []
        for i, (left, right) in enumerate(spans):
            fx_ticks.ingest(root, source(tmp_path / "export.csv", *rows[left : right + 1]), PROFILE)
            expected.append(independent_minutes(facts, spans[: i + 1]))
            with sqlite3.connect(root / fx_ticks.DATABASE) as db:
                for seq, bars in enumerate(expected, 1):
                    assert stored(db, seq) == bars, (case, seq)


def test_legacy_and_interrupted_backfill(tmp_path, monkeypatch):
    root, export = tmp_path / "store", tmp_path / "export.csv"
    first = fx_ticks.ingest(root, source(export, row("12:00:00.000"), row("12:02:00.000")), PROFILE)
    fx_ticks.ingest(root, source(export, row("12:02:00.000"), row("12:04:00.000")), PROFILE)
    with sqlite3.connect(root / fx_ticks.DATABASE) as db:
        before = [stored(db, i) for i in (1, 2)]
        pins = db.execute("SELECT * FROM revisions ORDER BY seq").fetchall()
        old_format(db)
    with fx_ticks.reader(root, first["revision_id"]) as reader:
        slow = reader.completed(reader.bounds, 60, study=True)
    derive = fx_ticks._derive_minutes

    def interrupt(*args, **kwargs):
        derive(*args, **kwargs)
        raise KeyboardInterrupt

    with monkeypatch.context() as patch:
        patch.setattr(fx_ticks, "_derive_minutes", interrupt)
        with pytest.raises(KeyboardInterrupt):
            fx_ticks.backfill(root)
    with sqlite3.connect(root / fx_ticks.DATABASE) as db:
        assert not fx_ticks._minute_tables(db)
    assert (
        fx_ticks.backfill(root)
        == fx_ticks.verify(root)
        == {"pass": True, "series": 1, "revisions": 2}
    )
    with sqlite3.connect(root / fx_ticks.DATABASE) as db:
        assert db.execute("SELECT * FROM revisions ORDER BY seq").fetchall() == pins
        assert [stored(db, i) for i in (1, 2)] == before
    with fx_ticks.reader(root, first["revision_id"]) as reader:
        assert reader.completed(reader.bounds, 60, study=True) == slow


def unsealed_store(tmp_path, *, middle):
    """Import one revision as a version without minute tables would: no bars, seal or mark."""
    root, export = tmp_path / "store", tmp_path / "export.csv"
    facts = [(i * 20000, 100000 + i * 7 % 5, 100003 + i * 7 % 5) for i in range(22)]
    rows = [
        row(
            f"12:{ms // 60000:02}:{ms // 1000 % 60:02}.000",
            f"1.{bid - 100000:05}",
            f"1.{ask - 100000:05}",
        )
        for ms, bid, ask in facts
    ]
    spans = [(0, 7), (6, 14), (13, 21)][: 3 if middle else 2]
    pins = []
    for i, (left, right) in enumerate(spans):
        with pytest.MonkeyPatch.context() as patch:
            if i == 1:
                patch.setattr(fx_ticks, "_install_minutes", lambda db: None)
                patch.setattr(fx_ticks, "_derive_minutes", lambda *args, **kwargs: None)
            pins.append(
                fx_ticks.ingest(root, source(export, *rows[left : right + 1]), PROFILE)[
                    "revision_id"
                ]
            )
    return root, pins, [independent_minutes(facts, spans[: i + 1]) for i in range(len(spans))]


def dump(root):
    with sqlite3.connect(root / fx_ticks.DATABASE) as db:
        return list(db.iterdump())


@pytest.mark.parametrize("middle", [False, True], ids=["latest", "middle"])
def test_backfill_repairs_revision_imported_without_minutes(tmp_path, middle):
    root, pins, expected = unsealed_store(tmp_path, middle=middle)
    with sqlite3.connect(root / fx_ticks.DATABASE) as db:
        assert stored(db, 2) == []
        assert db.execute("SELECT seq FROM minute_sets ORDER BY seq").fetchall() == (
            [(1,), (3,)] if middle else [(1,)]
        )
        assert db.execute("SELECT * FROM minute_pending").fetchall() == []
        tables = ("revisions", "ticks", "active")
        before = [db.execute(f"SELECT * FROM {name}").fetchall() for name in tables]
    with pytest.raises(ValueError, match="fx_ticks_minute_set_missing"):
        with fx_ticks.reader(root, pins[1]):
            pytest.fail("revision without minutes opened")
    with pytest.raises(ValueError, match="fx_ticks_minute_set_missing"):
        fx_ticks.verify(root)
    if not middle:
        with pytest.raises(ValueError, match="fx_ticks_minute_set_missing"):
            list(fx_ticks.active_study_series(root))

    result = {"pass": True, "series": 1, "revisions": len(pins)}
    assert fx_ticks.backfill(root) == fx_ticks.verify(root) == result
    with sqlite3.connect(root / fx_ticks.DATABASE) as db:
        assert [stored(db, seq) for seq in range(1, len(pins) + 1)] == expected
        assert [db.execute(f"SELECT * FROM {name}").fetchall() for name in tables] == before
    for pin in pins:
        with fx_ticks.reader(root, pin) as reader:
            assert reader.completed(reader.bounds, 60, study=True)
    assert len(list(fx_ticks.active_study_series(root))) == 1
    repaired = dump(root)
    assert fx_ticks.backfill(root) == result
    assert dump(root) == repaired


@pytest.mark.parametrize("damage", ["bars_without_seal", "tick", "interrupted"])
def test_backfill_failure_leaves_unsealed_revision_unchanged(tmp_path, monkeypatch, damage):
    root, pins, expected = unsealed_store(tmp_path, middle=True)
    error, reason = ValueError, "fx_ticks_minute_set_missing"
    with sqlite3.connect(root / fx_ticks.DATABASE) as db:
        if damage == "bars_without_seal":
            # Even one correct minute must not be adopted without its seal.
            db.execute("INSERT INTO minute_bars VALUES(2,?,?,?,?,?,?,?)", expected[1][0])
        elif damage == "tick":
            db.execute("DROP TRIGGER ticks_UPDATE")
            db.execute("UPDATE ticks SET ask=ask+1 WHERE seq=2")
            reason = "fx_ticks_manifest_mismatch"
    if damage == "interrupted":
        error, reason = KeyboardInterrupt, None
        derive = fx_ticks._derive_minutes

        def interrupt(*args, **kwargs):
            derive(*args, **kwargs)
            if kwargs["publish"]:
                raise KeyboardInterrupt

        monkeypatch.setattr(fx_ticks, "_derive_minutes", interrupt)
    before = dump(root)
    with pytest.raises(error, match=reason):
        fx_ticks.backfill(root)
    assert dump(root) == before
    with pytest.raises(ValueError, match="fx_ticks_minute_set_missing"):
        with fx_ticks.reader(root, pins[1]):
            pytest.fail("revision without minutes opened")


@pytest.mark.parametrize(
    "mutation", ["price", "delete", "extra", "foreign", "hash", "missing_seal", "tick", "chain"]
)
def test_reader_integrity_boundaries(tmp_path, mutation):
    from liqva.sdk_fx_bars import FXBarRequest

    root, export = tmp_path / "store", tmp_path / "ticks.csv"
    fx_ticks.ingest(root, source(export, row("12:00:00.000"), row("12:01:00.000")), PROFILE)
    pin = fx_ticks.ingest(root, source(export, row("12:01:00.000"), row("12:03:00.000")), PROFILE)
    with sqlite3.connect(root / fx_ticks.DATABASE) as db:
        statements = {
            "price": (
                "DROP TRIGGER minute_bars_UPDATE",
                "UPDATE minute_bars SET high=high+1 WHERE seq=2",
            ),
            "delete": ("DROP TRIGGER minute_bars_DELETE", "DELETE FROM minute_bars WHERE seq=2"),
            "extra": (
                "INSERT INTO minute_bars SELECT 2,minute+1,open,high,low,close,changes,spread FROM minute_bars WHERE seq=1",
            ),
            "foreign": (
                "DROP TRIGGER minute_bars_UPDATE",
                "UPDATE minute_bars SET seq=1 WHERE seq=2 AND minute=(SELECT max(minute) FROM minute_bars)",
            ),
            "hash": (
                "DROP TRIGGER minute_sets_UPDATE",
                "UPDATE minute_sets SET sha=(SELECT sha FROM minute_sets WHERE seq=1) WHERE seq=2",
            ),
            "missing_seal": (
                "DROP TRIGGER minute_sets_DELETE",
                "DELETE FROM minute_sets WHERE seq=2",
            ),
            "tick": ("DROP TRIGGER ticks_UPDATE", "UPDATE ticks SET ask=ask+1 WHERE seq=1"),
            "chain": (
                "DROP TRIGGER revisions_UPDATE",
                "UPDATE revisions SET last_us=last_us+1000 WHERE seq=1",
            ),
        }
        for sql in statements[mutation]:
            db.execute(sql)
    if mutation == "tick":
        with fx_ticks.reader(root, pin["revision_id"]) as reader:
            assert reader.completed(reader.bounds, 60, study=True)
            with pytest.raises(ValueError, match="fx_ticks_manifest_mismatch"):
                list(
                    reader.completed_bars(
                        FXBarRequest(reader.bounds, 60, "bid", reader.bounds.end_us)
                    )
                )
    else:
        with pytest.raises(ValueError, match="fx_ticks_(minute|manifest)"):
            with fx_ticks.reader(root, pin["revision_id"]):
                pytest.fail("damaged revision opened")
    with pytest.raises(ValueError):
        fx_ticks.verify(root)


def test_study_and_catalog_do_not_read_ticks(tmp_path, monkeypatch):
    from contextlib import contextmanager

    root = tmp_path / "store"
    pin = fx_ticks.ingest(
        root, source(tmp_path / "ticks.csv", row("12:00:00.000"), row("12:02:00.000")), PROFILE
    )
    database = fx_ticks._database

    @contextmanager
    def guard(*args, **kwargs):
        with database(*args, **kwargs) as db:
            db.set_authorizer(
                lambda action, table, *_: sqlite3.SQLITE_DENY
                if action == sqlite3.SQLITE_READ and table == "ticks"
                else sqlite3.SQLITE_OK
            )
            yield db

    monkeypatch.setattr(fx_ticks, "_database", guard)
    assert list(fx_ticks.active_study_series(root))[0]["coverage"]["observed_minutes"] == "1"
    with fx_ticks.reader(root, pin["revision_id"]) as reader:
        assert reader.quality(reader.bounds)
        assert reader.completed(reader.bounds, 60, study=True)


@pytest.mark.parametrize("tf", [900, 3600, 14400])
@pytest.mark.parametrize("fvg", [False, True], ids=["swing", "fvg"])
def test_study_evidence_binding_and_artifact_are_identical(tmp_path, tf, fvg):
    from itertools import batched
    from datetime import datetime, timedelta

    from liqva import fx_study, study_artifact
    from liqva.domain.features import BarRecord
    from liqva.domain.event_source import detector_for
    from liqva.study_job_contract import FvgStudyRequest, StreamedStudyRequest

    root = tmp_path / "fx"
    start = datetime(2025, 1, 6, 2)
    ticks = []
    for n in range(3 * 1440 + 1):
        t = start + timedelta(minutes=n)
        bid = 20000 + (n // 47 % 5) * 25
        ticks.append(
            row(
                t.strftime("%H:%M:00.000"),
                f"1.{bid:05}",
                f"1.{bid + 2:05}",
                day=t.strftime("%Y.%m.%d"),
            )
        )
    pin = fx_ticks.ingest(root, source(tmp_path / "input.csv", *ticks), PROFILE)
    sha = pin["revision_id"].removeprefix(fx_ticks.REVISION_PREFIX)
    fields = dict(
        series_family=fx_ticks.FAMILY,
        series_id=fx_ticks.study_series_id(PROFILE),
        revision_id=fx_ticks.study_revision_id(sha),
        manifest_sha256=sha,
        start_us=str(utc(2, 0)),
        end_us=str(utc(22, 0, day=8)),
        timeframe_s=str(tf),
        horizons_us=[str(tf * 1000000)],
        max_delay_us="0",
        controls_us=[],
        overlap="allow",
    )
    req = (
        FvgStudyRequest.model_validate(
            dict(**fields, rule="strict-three-candle-fvg-v1", direction="bullish")
        )
        if fvg
        else StreamedStudyRequest.model_validate(dict(**fields, left="1", right="1", side="high"))
    )

    def run(name):
        prepared = fx_study.prepare(root, req, lambda: None)
        series = prepared.protocol.series

        def records():
            return (BarRecord(series.bars, b) for b in prepared.bars)

        directory = tmp_path / name
        study_artifact.write_artifact(
            directory,
            batched(records(), 13),
            detector_for(series).results(records(), series, check=lambda: None),
            prepared.protocol,
        )
        return prepared, {
            file.name: file.read_bytes() for file in directory.iterdir() if file.is_file()
        }

    fast = run("fast")
    with sqlite3.connect(root / fx_ticks.DATABASE) as db:
        old_format(db)
    assert fast == run("legacy")
