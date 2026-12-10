from datetime import datetime
from typing import Literal

from ohsome_filter_to_sql import OhsomeFilter
from shapely.geometry import MultiPolygon, Polygon

from ohsome_api.db.extraction.features import extract_features as extract_features_
from ohsome_api.parquet import FEATURES, ArrowSink, ParquetSink, Sink
from ohsome_api.service.extraction.streaming import Stream, encode, start_stream


async def extract_features(
    ohsome_filter: OhsomeFilter,
    aoi: Polygon | MultiPolygon,
    clip: bool,
    start: datetime | Literal["latest"],
    end: datetime | Literal["latest"],
    contributions: bool,
    sink_type: type[Sink],
) -> Stream:
    """Extract features from database batch wise."""
    producer = extract_features_(ohsome_filter, aoi, clip, start, end, contributions)
    return await start_stream(encode(sink_type, FEATURES, producer))


async def extract_features_as_parquet(
    ohsome_filter: OhsomeFilter,
    aoi: Polygon | MultiPolygon,
    clip: bool,
    start: datetime | Literal["latest"],
    end: datetime | Literal["latest"],
    contributions: bool,
) -> Stream:
    return await extract_features(
        ohsome_filter, aoi, clip, start, end, contributions, ParquetSink
    )


async def extract_features_as_arrow(
    ohsome_filter: OhsomeFilter,
    aoi: Polygon | MultiPolygon,
    clip: bool,
    start: datetime | Literal["latest"],
    end: datetime | Literal["latest"],
    contributions: bool,
) -> Stream:
    return await extract_features(
        ohsome_filter, aoi, clip, start, end, contributions, ArrowSink
    )
