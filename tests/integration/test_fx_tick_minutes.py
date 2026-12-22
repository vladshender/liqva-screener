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
