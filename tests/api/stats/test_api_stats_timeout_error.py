from fastapi.testclient import TestClient
from pytest import MonkeyPatch
from starlette.status import HTTP_504_GATEWAY_TIMEOUT

from ohsome_api.config import Config
from ohsome_api.db.db import db


async def test_stats_features_query_timeout(
    client: TestClient,
    aoi_wkt_heigit: dict,
    monkeypatch: MonkeyPatch,
):
    monkeypatch.setenv("OHSOME_API__OHSOMEDB__TIMEOUT_STATS", "0.01")
    monkeypatch.setattr("ohsome_api.db.db.CONFIG", Config())

    client.portal.call(db.disconnect)  # type: ignore
    client.portal.call(db.connect)  # type: ignore

    response = client.post(
        "/stats/features/area.json",
        json={
            "filter": "building=* and building!=no and type:way",
            "time": {
                "start": "earliest",
                "end": "latest",
                "interval": "P1M",
            },
            "aoi": aoi_wkt_heigit,
        },
    )
    assert response.status_code == HTTP_504_GATEWAY_TIMEOUT
    assert response.headers["content-type"] == "application/json"
    assert response.json() == {
        "type": "QueryTimeoutError",
        "error": (
            "Query timeout limit has been exceeded. "
            "For statistics requests the timeout limit is 180s. "
            "For extraction requests the timeout limit is 180s. "
            "Try reducing request complexity "
            "(e.g. simplify the geometry, make it smaller "
            "or reduce the number of points/bins of the time series/bins "
            "and try again."
        ),
    }


async def test_stats_features_connection_timeout(
    client: TestClient,
    aoi_wkt_heigit: dict,
    monkeypatch: MonkeyPatch,
):
    monkeypatch.setenv("OHSOME_API__OHSOMEDB__pool_max_size_stats", "1")
    monkeypatch.setenv("OHSOME_API__OHSOMEDB__pool_acquire_timeout", "1")
    monkeypatch.setattr("ohsome_api.db.db.CONFIG", Config())

    async def slow_fetch_rows(sql, *args):
        return await db.fetch_rows("SELECT pg_sleep(1)")

    monkeypatch.setattr(db, "fetch_rows", slow_fetch_rows)

    client.portal.call(db.disconnect)  # type: ignore
    client.portal.call(db.connect)  # type: ignore

    async def acquire():
        assert db.pool is not None
        return await db.pool.acquire()

    connection = client.portal.call(acquire)  # ty: ignore[missing-union-attribute]

    body = {
        "filter": "building=* and building!=no and type:way",
        "time": {"start": "earliest", "end": "latest", "interval": "P1M"},
        "aoi": aoi_wkt_heigit,
    }

    try:
        response = client.post("/stats/features/area.json", json=body)
    finally:
        client.portal.call(db.pool.release, connection)  # ty: ignore[missing-union-attribute]

    assert response.status_code == HTTP_504_GATEWAY_TIMEOUT
    assert response.headers["content-type"] == "application/json"
    assert response.json() == {
        "type": "PoolAcquireTimeoutError",
        "error": (
            "Could not acquire database connection. "
            "The service is temporarily busy. Please retry shortly."
        ),
    }
