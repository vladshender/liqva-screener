"""Additive instrument-aware boundary over the already owned v1 Store."""

from collections import Counter
from datetime import date
import json
import re
from typing import Any, Literal

from fastapi import FastAPI, Query, Request

from liqva.api.contracts import BarResponse, IntegerText, PairResponse, StrictModel
from liqva.domain import Feed, Identity, Market, MAX_TIME_US, MIN_TIME_US, Profile, epoch_us
from liqva.domain.v2 import CRYPTO, FX, Instrument, MarketType, SeriesIdentity
from liqva.migration import legacy_exclusions, legacy_identity
from liqva.services.bars import Bars
from liqva.services.pairs import read_pairs
from liqva.storage import Store, StorageError, series_key


class V2InstrumentDTO(StrictModel):
    identity_version: Literal["instrument-v2"]
    provider: Literal["binance", "dukascopy"]
    venue: Literal["binance", "otc"]
    asset_class: Literal["crypto", "forex"]
    market: Literal["spot", "usd_m_perpetual", "forex"]
    symbol: str
    base_currency: str
    quote_currency: str
    settlement_currency: str | None


class V2CatalogEntry(StrictModel):
    instrument_id: str
    instrument: V2InstrumentDTO
    event_kinds: list[Literal["trade", "agg_trade", "quote"]]
    capabilities: list[str]
    qualification: Literal["type_catalog_only"] = "type_catalog_only"
    reason: Literal["not_data_or_model_qualification"] = "not_data_or_model_qualification"
    from_us: Literal["0"] = "0"
    to_us: Literal["4102444800000000"] = "4102444800000000"


class V2NumericDTO(StrictModel):
    id: Literal["decimal38-8-8-v1"]
    price_scale: Literal["8"]
    qty_scale: Literal["8"]
    precision: Literal["38"]


class V2IdentityDTO(StrictModel):
    identity_version: Literal["series-v2"]
    instrument: V2InstrumentDTO
    event_kind: Literal["trade", "agg_trade"]
    feed: Literal["raw", "agg"]
    source_profile: Literal["vision_archive", "synthetic_fixture"]
    source_profile_version: Literal["legacy-v1"]
    time_profile: str
    numeric_profile: V2NumericDTO
    instrument_spec_version: Literal["fixture-v1"]
    normalizer_version: Literal["v1"]
    schema_version: Literal["v2"]


class V2Bounds(StrictModel):
    from_us: IntegerText
    to_us: IntegerText


class V2QueryBounds(V2Bounds):
    max_days: Literal["31"] = "31"
    max_page_rows: Literal["5000"] = "5000"
    max_pair_rows: Literal["2000"] = "2000"
    timeframes: tuple[Literal["1m"], Literal["5m"], Literal["15m"]] = ("1m", "5m", "15m")


class V2LegacyRef(StrictModel):
    series_id: str
    revision_id: str


class V2Qualification(StrictModel):
    data: Literal["legacy_snapshot", "unavailable"]
    model: Literal["not_qualified"] = "not_qualified"
    rights: Literal["research_only"] = "research_only"
    reason: Literal["legacy_compatibility_only", "revision_unavailable"]


class V2Dataset(StrictModel):
    series_id: str
    instrument_id: str
    identity: V2IdentityDTO
    legacy: V2LegacyRef
    data_bounds: V2Bounds
    query_bounds: V2QueryBounds
    date_count: IntegerText
    observed_at_us: IntegerText
    validation_methods: list[str]
    exclusions: list[V2Bounds]
    qualification: V2Qualification
    capabilities: list[Literal["bars", "delta", "cvd", "paired_comparison"]]


class V2Meta(StrictModel):
    request_id: str
    contract_version: Literal["v2"] = "v2"
    truncated: Literal[False] = False


class V2CatalogEnvelope(StrictModel):
    data: list[V2CatalogEntry]
    meta: V2Meta


class V2DatasetEnvelope(StrictModel):
    data: list[V2Dataset]
    meta: "V2InventoryMeta"


class V2InventoryMeta(V2Meta):
    availability: Literal["available", "unavailable"]
    reason: Literal["legacy_datasets_listed", "no_imported_datasets"]


class V2RevisionEnvelope(StrictModel):
    data: V2Dataset
    meta: V2Meta


class V2ReadMeta(V2Meta):
    dataset: V2Dataset
    config_hash: str
    quality_summary: dict[str, IntegerText]
    next_cursor: str | None


class V2BarsEnvelope(StrictModel):
    data: list[BarResponse]
    meta: V2ReadMeta


class V2PairMeta(V2Meta):
    spot: V2Dataset
    perp: V2Dataset
    mask_version: Literal["paired-union-v1"]
    spot_config_hash: str
    perp_config_hash: str
    quality_summary: dict[str, IntegerText]


class V2PairsEnvelope(StrictModel):
    data: list[PairResponse]
    meta: V2PairMeta


def instruments() -> list[Instrument]:
    return [Instrument.crypto(s, m) for s in CRYPTO for m in (MarketType.SPOT, MarketType.PERP)] + [
        Instrument.forex(s) for s in FX
    ]


def mapped(row: dict[str, Any]) -> SeriesIdentity:
    try:
        raw = json.loads(row["identity_json"])
        identity = Identity(
            Market(raw["market"]),
            Feed(raw["feed"]),
            Profile(raw["profile"]),
            raw["metadata_version"],
            raw["normalizer_version"],
        )
        if raw != identity.__dict__ or series_key(identity) != row["id"]:
            raise ValueError("identity_mismatch")
        return legacy_identity(identity)
    except (ValueError, KeyError, TypeError):
        raise StorageError("unsupported_query") from None


def resolve(store: Store, series_id: str, instrument_id: str) -> dict[str, Any]:
    if not re.fullmatch(r"s2_[0-9a-f]{64}", series_id) or not re.fullmatch(
        r"i2_[0-9a-f]{64}", instrument_id
    ):
        raise StorageError("invalid_parameters")
    for row in store.series():
        identity = mapped(row)
        if identity.id == series_id:
            if identity.instrument.id != instrument_id:
                raise StorageError("invalid_parameters")
            return row
    raise StorageError("not_found")


def dataset(store: Store, row: dict[str, Any], revision: str | None = None) -> dict[str, Any]:
    from liqva.api import require_uuid

    identity = mapped(row)
    revision = require_uuid(revision or row["active_id"])
    # Metadata for unavailable active revisions remains visible, without reading/fallback.
    with store.db() as db:
        record = db.execute(
            "SELECT manifest_json,available FROM dataset_revisions WHERE series_id=? AND id=?",
            (row["id"], revision),
        ).fetchone()
    if record is None:
        raise StorageError("revision_unavailable")
    manifest = json.loads(record["manifest_json"])
    if (
        manifest["revision_id"] != revision
        or manifest["series_id"] != row["id"]
        or manifest["identity"] != json.loads(row["identity_json"])
    ):
        raise StorageError("revision_unavailable")
    days = sorted(manifest["partitions"])
    first = (date.fromisoformat(days[0]) - date(1970, 1, 1)).days * 86400000000
    last = (date.fromisoformat(days[-1]) - date(1970, 1, 1)).days * 86400000000 + 86400000000
    available = bool(record["available"])
    return {
        "series_id": identity.id,
        "instrument_id": identity.instrument.id,
        "identity": identity.payload(),
        "legacy": {"series_id": row["id"], "revision_id": revision},
        "data_bounds": {"from_us": str(first), "to_us": str(last)},
        "query_bounds": {"from_us": str(MIN_TIME_US), "to_us": str(MAX_TIME_US)},
        "date_count": str(len(days)),
        "observed_at_us": manifest["observed_at_us"],
        "validation_methods": sorted(
            {p["quality"]["method"] for p in manifest["partitions"].values()}
        ),
        "exclusions": [
            {"from_us": str(r.start_us), "to_us": str(r.end_us)}
            for r in legacy_exclusions(identity)
        ],
        "qualification": {
            "data": "legacy_snapshot" if available else "unavailable",
            "reason": "legacy_compatibility_only" if available else "revision_unavailable",
        },
        "capabilities": ["bars", "delta", "cvd", "paired_comparison"] if available else [],
    }


def install(application: FastAPI) -> None:
    from liqva.api import bar_payload, config_hash, envelope, query_fields, require_uuid, run_query

    def reply(request: Request, data: object, **meta: object) -> dict[str, object]:
        return envelope(request, data, contract_version="v2", **meta)

    @application.get("/api/v2/instruments", response_model=V2CatalogEnvelope)
    def catalog(request: Request) -> dict[str, object]:
        query_fields(request, set())
        return reply(
            request,
            [
                {
                    "instrument_id": i.id,
                    "instrument": i.payload(),
                    "event_kinds": ["quote"]
                    if i.market == MarketType.FOREX
                    else ["trade", "agg_trade"],
                    "capabilities": ["bid_ask_quotes"]
                    if i.market == MarketType.FOREX
                    else ["executed_volume", "delta", "cvd"],
                }
                for i in instruments()
            ],
        )

    @application.get("/api/v2/datasets", response_model=V2DatasetEnvelope)
    def datasets(request: Request, instrument_id: str | None = None) -> dict[str, object]:
        query_fields(request, {"instrument_id"})
        if instrument_id is not None and instrument_id not in {i.id for i in instruments()}:
            raise StorageError("invalid_parameters")
        store = request.app.state.store
        result = [
            dataset(store, r)
            for r in store.series()
            if instrument_id is None or mapped(r).instrument.id == instrument_id
        ]
        return reply(
            request,
            result,
            availability="available" if result else "unavailable",
            reason="legacy_datasets_listed" if result else "no_imported_datasets",
        )

    @application.get(
        "/api/v2/datasets/{series_id}/revisions/{revision_id}", response_model=V2RevisionEnvelope
    )
    def revision(
        request: Request, series_id: str, revision_id: str, instrument_id: str
    ) -> dict[str, object]:
        query_fields(request, {"instrument_id"})
        store = request.app.state.store
        row = resolve(store, series_id, instrument_id)
        result = dataset(store, row, require_uuid(revision_id))
        store.snapshot(row["id"], revision_id)
        return reply(request, result)

    @application.get("/api/v2/datasets/{series_id}/bars", response_model=V2BarsEnvelope)
    async def bars(
        request: Request,
        series_id: str,
        instrument_id: str,
        revision_id: str,
        from_us: str,
        to_us: str,
        tf: Literal["1m", "5m", "15m"] = "1m",
        cursor: str | None = None,
        limit: int = Query(default=2000, ge=1, le=5000),
    ) -> dict[str, object]:
        query_fields(
            request, {"instrument_id", "revision_id", "from_us", "to_us", "tf", "cursor", "limit"}
        )
        store = request.app.state.store
        row = resolve(store, series_id, instrument_id)
        revision_id = require_uuid(revision_id)
        try:
            start, end = epoch_us(from_us, "us"), epoch_us(to_us, "us", endpoint=True)
        except ValueError:
            raise StorageError("invalid_parameters") from None
        binding = {
            "endpoint": "v2-bars",
            "series_id": series_id,
            "instrument_id": instrument_id,
            "revision_id": revision_id,
            "from_us": from_us,
            "to_us": to_us,
            "tf": tf,
            "limit": limit,
        }
        decoded = request.app.state.security.decode(cursor) if cursor else None
        if decoded and decoded.get("binding") != binding:
            raise StorageError("invalid_cursor")
        snapshot, rows = await run_query(
            request,
            Bars(store).read,
            row["id"],
            start,
            end,
            {"1m": 60, "5m": 300, "15m": 900}[tf],
            revision_id,
        )
        summary = {k: str(v) for k, v in Counter(str(r["coverage"]) for r in rows).items()}
        if decoded:
            rows = [r for r in rows if int(str(r["start_us"])) > int(decoded["last"])]
        page = rows[:limit]
        next_cursor = (
            request.app.state.security.encode(
                {"binding": binding, "last": str(page[-1]["start_us"])}
            )
            if len(rows) > limit
            else None
        )
        return reply(
            request,
            [bar_payload(r) for r in page],
            dataset=dataset(store, row, snapshot["revision_id"]),
            config_hash=config_hash(tf),
            quality_summary=summary,
            next_cursor=next_cursor,
        )

    @application.get("/api/v2/pairs", response_model=V2PairsEnvelope)
    async def pairs(
        request: Request,
        spot_series_id: str,
        perp_series_id: str,
        spot_instrument_id: str,
        perp_instrument_id: str,
        spot_revision_id: str,
        perp_revision_id: str,
        from_us: str,
        to_us: str,
        tf: Literal["1m", "5m", "15m"] = "1m",
    ) -> dict[str, object]:
        query_fields(
            request,
            {
                "spot_series_id",
                "perp_series_id",
                "spot_instrument_id",
                "perp_instrument_id",
                "spot_revision_id",
                "perp_revision_id",
                "from_us",
                "to_us",
                "tf",
            },
        )
        store = request.app.state.store
        spot, perp = (
            resolve(store, spot_series_id, spot_instrument_id),
            resolve(store, perp_series_id, perp_instrument_id),
        )
        a, b = mapped(spot), mapped(perp)
        if (
            a.instrument.market != MarketType.SPOT
            or b.instrument.market != MarketType.PERP
            or a.instrument.symbol != b.instrument.symbol
            or a.feed != b.feed
            or a.source_profile != b.source_profile
            or a.numeric_profile != b.numeric_profile
        ):
            raise StorageError("invalid_parameters")
        try:
            start, end = epoch_us(from_us, "us"), epoch_us(to_us, "us", endpoint=True)
        except ValueError:
            raise StorageError("invalid_parameters") from None
        meta, rows = await run_query(
            request,
            read_pairs,
            Bars(store),
            spot["id"],
            perp["id"],
            start,
            end,
            {"1m": 60, "5m": 300, "15m": 900}[tf],
            require_uuid(spot_revision_id),
            require_uuid(perp_revision_id),
        )
        return reply(
            request,
            [{**r, "spot": bar_payload(r["spot"]), "perp": bar_payload(r["perp"])} for r in rows],
            spot=dataset(store, spot, meta["spot_revision_id"]),
            perp=dataset(store, perp, meta["perp_revision_id"]),
            mask_version=meta["mask_version"],
            spot_config_hash=config_hash(tf),
            perp_config_hash=config_hash(tf),
            quality_summary={
                k: str(v) for k, v in Counter(str(r["shared_coverage"]) for r in rows).items()
            },
        )
