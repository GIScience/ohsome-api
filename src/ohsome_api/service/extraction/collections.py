from collections.abc import AsyncGenerator
from contextlib import aclosing
from datetime import datetime
from typing import Literal

from ohsome_filter_to_sql import OhsomeFilter
from shapely.geometry import MultiPolygon, Polygon

from ohsome_api.db.extraction.features_collection import (
    extract_features_collection as extract_features_collection_,
)
from ohsome_api.db.extraction.features_collection import (
    extract_features_collection_members_collections,
    extract_features_collection_members_features,
)
from ohsome_api.models import ExtractionRow
from ohsome_api.parquet import FEATURES, MEMBERS, ArrowSink, ParquetSink, Sink
from ohsome_api.service.extraction.streaming import (
    Batch,
    Stream,
    encode,
    map_batches,
    start_stream,
)


async def extract_features_collection(
    ohsome_filter: OhsomeFilter,
    member_filter: OhsomeFilter,
    aoi: Polygon | MultiPolygon,
    clip: bool,
    time: datetime | Literal["latest"],
    sink_type: type[Sink],
) -> Stream:
    """Extract features from database batch wise."""

    async def with_members(collections: Batch) -> list[ExtractionRow]:
        return await extract_features_collection_members_collections(
            collections,
            member_filter,
            aoi,
            clip,
            time,
        )

    batches = map_batches(
        extract_features_collection_(ohsome_filter, aoi, time), with_members
    )
    return await start_stream(encode(sink_type, FEATURES, batches))


async def extract_features_collections_as_parquet(
    ohsome_filter: OhsomeFilter,
    member_filter: OhsomeFilter,
    aoi: Polygon | MultiPolygon,
    clip: bool,
    time: datetime | Literal["latest"],
) -> Stream:
    return await extract_features_collection(
        ohsome_filter, member_filter, aoi, clip, time, ParquetSink
    )


async def extract_features_collections_as_arrow(
    ohsome_filter: OhsomeFilter,
    member_filter: OhsomeFilter,
    aoi: Polygon | MultiPolygon,
    clip: bool,
    time: datetime | Literal["latest"],
) -> Stream:
    return await extract_features_collection(
        ohsome_filter, member_filter, aoi, clip, time, ArrowSink
    )


async def extract_features_collections_members(
    ohsome_filter: OhsomeFilter,
    member_filter: OhsomeFilter,
    aoi: Polygon | MultiPolygon,
    clip: bool,
    time: datetime | Literal["latest"],
    sink_type: type[Sink],
) -> Stream:
    """Extract features from database batch wise."""

    async def members(batches: AsyncGenerator[Batch]) -> AsyncGenerator[Batch]:
        # one batch of collections results in several batches of members
        async with aclosing(batches):
            async for collections in batches:
                member_batches = extract_features_collection_members_features(
                    collections,
                    member_filter,
                    aoi,
                    clip,
                    time,
                )
                async with aclosing(member_batches):
                    async for batch in member_batches:
                        yield batch
                        del batch
                del collections, member_batches

    batches = members(extract_features_collection_(ohsome_filter, aoi, time))
    return await start_stream(encode(sink_type, MEMBERS, batches))


async def extract_features_collections_members_as_parquet(
    ohsome_filter: OhsomeFilter,
    member_filter: OhsomeFilter,
    aoi: Polygon | MultiPolygon,
    clip: bool,
    time: datetime | Literal["latest"],
) -> Stream:
    return await extract_features_collections_members(
        ohsome_filter, member_filter, aoi, clip, time, ParquetSink
    )


async def extract_features_collections_members_as_arrow(
    ohsome_filter: OhsomeFilter,
    member_filter: OhsomeFilter,
    aoi: Polygon | MultiPolygon,
    clip: bool,
    time: datetime | Literal["latest"],
) -> Stream:
    return await extract_features_collections_members(
        ohsome_filter, member_filter, aoi, clip, time, ArrowSink
    )
