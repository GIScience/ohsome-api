from contextlib import aclosing

import anyio
from fastapi.testclient import TestClient
from pytest import MonkeyPatch
from starlette.status import HTTP_200_OK

from ohsome_api.config import Config
from ohsome_api.db.db import db

PARQUET_MAGIC = b"PAR1"


async def test_extraction_features_timeout(
    client: TestClient,
    aoi_wkt_audimax: dict,
    monkeypatch: MonkeyPatch,
):
    monkeypatch.setenv("OHSOME_API__TIMEOUT_EXTRACTION", "1")
    monkeypatch.setattr("ohsome_api.routers.extraction.response.CONFIG", Config())

    fetch_batch = db.fetch_batch

    async def slow_fetch_batch(sql, *args, **kwargs):
        # The first batch must arrive quickly: it is fetched in the route handler
        # (start_stream), before StreamResponse starts the timeout.
        async with aclosing(fetch_batch(sql, *args, **kwargs)) as batches:
            async for batch in batches:
                yield batch
        await anyio.sleep(1)

    monkeypatch.setattr(db, "fetch_batch", slow_fetch_batch)

    body = {
        "filter": "id:node/1702635807",
        "time": "latest",
        "aoi": aoi_wkt_audimax,
    }
    response = client.post("/extraction/features.parquet", json=body)

    # Headers are sent before the timeout fires, so the status stays 200:
    # the timeout can only cut the body short.
    assert response.status_code == HTTP_200_OK
    # A complete Parquet file ends with its footer magic bytes.
    assert response.content.startswith(PARQUET_MAGIC)
    assert not response.content.endswith(PARQUET_MAGIC)
