"""Immutable derived bar artifacts and bounded pinned-prefix reads."""

from collections.abc import Iterator
import csv
from datetime import date
from pathlib import Path
from threading import Event, Lock, Timer
import time
from typing import Any

import duckdb

from liqva.domain import Market, PERP_EXCLUSION, Span
from liqva.domain.indicators import (
    ALGORITHM,
    Bar,
    DAY,
    FIELDS,
    NumericDomainError,
    aggregate_minutes,
    resample,
    with_cvd,
)
from liqva.ingest import Source
from liqva.storage import Store, StorageError, canonical

BAR_SCHEMA = {
    "tf_seconds": "INTEGER",
    "start_us": "BIGINT",
    "end_us": "BIGINT",
    "coverage": "VARCHAR",
    "reasons": "VARCHAR",
    **{
        field: "BIGINT"
        if field.endswith("count")
        else "DECIMAL(38,16)"
        if field == "quote_volume"
        else "DECIMAL(38,8)"
        for field in FIELDS
    },
}


class QueryControl:
    def __init__(self) -> None:
        self.cancelled = Event()
        self.lock = Lock()
        self.connection: duckdb.DuckDBPyConnection | None = None
        self.deadline = time.monotonic() + 30

    def cancel(self) -> None:
        with self.lock:
            self.cancelled.set()
            if self.connection is not None:
                self.connection.interrupt()

    def check(self) -> None:
        if time.monotonic() >= self.deadline:
            self.cancel()
        if self.cancelled.is_set():
            raise StorageError("query_cancelled")


def materialize(
    connection: duckdb.DuckDBPyConnection, source: Source, directory: Path, check_cancel: Any
) -> Path:
    day_us = (date.fromisoformat(source.day) - date(1970, 1, 1)).days * DAY
    cursor = connection.execute(
        "SELECT trade_time_us,source_event_id,price,qty_base,buyer_is_maker "
        "FROM semantic ORDER BY trade_time_us,source_event_id"
    )

    def facts() -> Iterator[Any]:
        while rows := cursor.fetchmany(4096):
            check_cancel()
            for t, event_id, price, qty, maker in rows:
                yield t, int(event_id), price, qty, maker

    minutes = aggregate_minutes(
        facts(),
        day_us,
        source.identity.feed,
        source.identity.market,
        source.complete,
        source.excluded,
    )
    scratch = directory / "bars.csv"
    with scratch.open("w", newline="", encoding="ascii") as handle:
        writer = csv.writer(handle)
        writer.writerow(BAR_SCHEMA)
        for tf in (60, 300, 900):
            for bar in resample(minutes, tf):
                values = bar.payload()
                writer.writerow([tf] + [values[key] for key in list(BAR_SCHEMA)[1:]])
    output = directory / "bars.parquet"
    connection.execute(
        "COPY (SELECT * FROM read_csv($input, columns=$schema, header=true, "
        "auto_detect=false, nullstr='')) TO $output (FORMAT PARQUET)",
        {"input": str(scratch), "schema": BAR_SCHEMA, "output": str(output)},
    )
    return output


def bar_from_row(row: tuple[Any, ...]) -> Bar:
    # tf_seconds is selected separately by the query.
    return Bar(*row)


class Bars:
    def __init__(self, store: Store) -> None:
        self.store = store

    def read(
        self,
        series_id: str,
        start: int,
        end: int,
        tf: int,
        revision: str | None = None,
        anchor: int | None = None,
        control: QueryControl | None = None,
    ) -> tuple[dict[str, Any], list[dict[str, object]]]:
        if not self.store.heavy.acquire(blocking=False):
            raise StorageError("capacity_busy")
        try:
            return self._read(series_id, start, end, tf, revision, anchor, control)
        finally:
            self.store.heavy.release()

    def _read(
        self,
        series_id: str,
        start: int,
        end: int,
        tf: int,
        revision: str | None = None,
        anchor: int | None = None,
        control: QueryControl | None = None,
        *,
        calculate_cvd: bool = True,
    ) -> tuple[dict[str, Any], list[dict[str, object]]]:
        """Pinned read inside an already owned analytical slot; pair owns the outer lifecycle."""
        try:
            Span(start, end)
        except ValueError:
            raise StorageError("invalid_parameters") from None
        width = tf * 1000000
        if tf not in (60, 300, 900) or start % width or end % width or end - start > 31 * DAY:
            raise StorageError("invalid_parameters")
        prefix = start // DAY * DAY if anchor is None else anchor
        if prefix > start or prefix % width or end - prefix > 32 * DAY:
            raise StorageError("invalid_anchor")
        if anchor is not None and end - prefix > 31 * DAY:
            raise StorageError("invalid_anchor")
        connection = None
        timer = None
        control = control or QueryControl()
        try:
            control.check()
            snapshot = self.store.snapshot(series_id, revision)
            for day, part in snapshot["partitions"].items():
                day_index = (date.fromisoformat(day) - date(1970, 1, 1)).days
                if prefix // DAY <= day_index <= (end - 1) // DAY and not any(
                    f.get("kind") == "bars" for f in part["files"]
                ):
                    raise StorageError("revision_unavailable")
            paths = [
                str(self.store.artifact(f["path"]))
                for day, part in snapshot["partitions"].items()
                if prefix // DAY
                <= (date.fromisoformat(day) - date(1970, 1, 1)).days
                < (end - 1) // DAY + 1
                for f in part["files"]
                if f.get("kind") == "bars"
            ]
            selected: dict[int, Bar] = {}
            if paths:
                connection = duckdb.connect(
                    config={
                        "memory_limit": self.store.limits.memory,
                        "threads": 2,
                        "max_temp_directory_size": "0B",
                    }
                )
                with control.lock:
                    control.connection = connection
                control.check()
                timer = Timer(max(0, control.deadline - time.monotonic()), control.cancel)
                timer.start()
                cursor = connection.execute(
                    "SELECT start_us,end_us,coverage,coalesce(reasons,''), "
                    + ",".join(FIELDS)
                    + " FROM read_parquet(?) WHERE tf_seconds=? "
                    "AND start_us>=? AND start_us<? ORDER BY start_us",
                    [paths, tf, prefix, end],
                )
                for row in cursor.fetchall():
                    selected[row[0]] = bar_from_row(row)
            bars = [
                selected.get(t, Bar(t, t + width, "unknown", "unknown"))
                for t in range(prefix, end, width)
            ]
            if snapshot["identity"]["market"] == Market.PERP:
                mask = Span(*PERP_EXCLUSION)
                bars = [
                    Bar(
                        b.start_us,
                        b.end_us,
                        "excluded",
                        ",".join(sorted({r for r in b.reasons.split(",") if r} | {"excluded"})),
                    )
                    if Span(b.start_us, b.end_us).overlaps(mask)
                    else b
                    for b in bars
                ]
            scope = canonical(
                [series_id, snapshot["revision_id"], tf, ALGORITHM, "standalone", anchor]
            )
            payload = (
                with_cvd(bars, scope, anchor) if calculate_cvd else [b.payload() for b in bars]
            )
            control.check()
            return snapshot, [b for b in payload if int(str(b["start_us"])) >= start]
        except NumericDomainError:
            raise StorageError("numeric_out_of_domain") from None
        except duckdb.Error:
            raise StorageError(
                "query_cancelled" if control.cancelled.is_set() else "query_failed"
            ) from None
        finally:
            if timer:
                timer.cancel()
                timer.join()
            with control.lock:
                control.connection = None
                if connection:
                    connection.close()
