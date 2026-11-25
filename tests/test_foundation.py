from decimal import Decimal, Inexact
from pathlib import Path

import duckdb
import pytest
from fastapi.encoders import jsonable_encoder
from fastapi.testclient import TestClient

from liqva.api import app
from scripts.precision_spike import checked_decimal, exact_product


def test_health_boundary() -> None:
    with TestClient(app, base_url="http://127.0.0.1:8765") as client:
        assert client.get("/api/v1/health").json()["status"] == "ok"
        assert client.get("/api/v1/health", headers={"Host": "evil.test"}).status_code == 403
        assert (
            client.get("/api/v1/health", headers={"Origin": "https://evil.test"}).status_code == 403
        )


def test_exact_parquet_roundtrip(tmp_path: Path) -> None:
    rows = [
        (
            "999999999999999999999999999999.12345678",
            "9999999999999999999999.1234567890123456",
            "99999999999999999999999999999999999999",
            1795000000123456,
        ),
        ("-0.00000001", "-0.0000000000000001", "9007199254740993", -(2**63)),
        (None, None, None, 2**63 - 1),
    ]
    path = str(tmp_path / "exact.parquet")
    with duckdb.connect() as writer:
        writer.execute(
            "CREATE TABLE spike (p DECIMAL(38,8), q DECIMAL(38,16), id DECIMAL(38,0), t BIGINT)"
        )
        writer.executemany("INSERT INTO spike VALUES (?, ?, ?, ?)", rows)
        writer.execute("COPY spike TO ? (FORMAT PARQUET)", [path])
    with duckdb.connect() as reader:
        actual = reader.execute("SELECT * FROM read_parquet(?) ORDER BY t", [path]).fetchall()
    expected = sorted(
        [tuple(Decimal(v) if v is not None else None for v in row[:3]) + (row[3],) for row in rows],
        key=lambda row: row[3],
    )
    assert actual == expected
    # Explicit string serialization: generic FastAPI Decimal encoding loses precision.
    wire = [
        {
            "p": str(p) if p is not None else None,
            "q": str(q) if q is not None else None,
            "id": str(i) if i is not None else None,
            "t": str(t),
        }
        for p, q, i, t in actual
    ]
    assert jsonable_encoder(wire) == wire
    assert wire[0]["id"] == "9007199254740993"


def test_duckdb_overwidth() -> None:
    with duckdb.connect() as connection:
        for sql in [
            "SELECT CAST('1000000000000000000000000000000' AS DECIMAL(38,8))",
            "SELECT CAST('9223372036854775808' AS BIGINT)",
        ]:
            with pytest.raises(duckdb.ConversionException):
                connection.execute(sql).fetchone()


def test_checked_precision_and_ratio() -> None:
    assert checked_decimal("1.000000000", 8) == Decimal("1")
    for value in ["1e2", "NaN", "Infinity", "+1", " 1", "١"]:
        with pytest.raises(ValueError):
            checked_decimal(value, 8)
    with pytest.raises(Inexact):
        checked_decimal("0.000000001", 8)
    with pytest.raises(ValueError, match="overflow"):
        checked_decimal("1" + "0" * 30, 8)
    assert exact_product(Decimal("123.12345678"), Decimal("0.00000001")) == Decimal(
        "0.0000012312345678"
    )
    with pytest.raises(ValueError, match="overflow"):
        exact_product(Decimal("1e22"), Decimal("1"))
    with duckdb.connect() as connection:
        # Document why SQL division cannot own authoritative ratios.
        assert connection.execute(
            "SELECT typeof(1::DECIMAL(38,8) / 3::DECIMAL(38,8))"
        ).fetchone() == ("DOUBLE",)
