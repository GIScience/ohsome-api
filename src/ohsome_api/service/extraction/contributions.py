from datetime import datetime
from typing import Literal

from ohsome_filter_to_sql import OhsomeFilter
from shapely.geometry import MultiPolygon, Polygon

from ohsome_api.db.extraction.contributions import (
    extract_contributions as extract_contributions_,
)
from ohsome_api.db.extraction.contributions import (
    join_changesets_to_extraction_rows,
)
from ohsome_api.parquet import CONTRIBUTIONS, ParquetSink, Sink
from ohsome_api.service.extraction.streaming import (
    Stream,
    encode,
    map_batches,
    start_stream,
)


async def extract_contributions(
    ohsome_filter: OhsomeFilter,
    aoi: Polygon | MultiPolygon,
    start: datetime,
    end: datetime | Literal["latest"],
    sink_type: type[Sink],
) -> Stream:
    batches = map_batches(
        extract_contributions_(ohsome_filter, aoi, start, end),
        join_changesets_to_extraction_rows,
    )
    return await start_stream(encode(sink_type, CONTRIBUTIONS, batches))


async def extract_contributions_as_parquet(
    ohsome_filter: OhsomeFilter,
    aoi: Polygon | MultiPolygon,
    start: datetime,
    end: datetime | Literal["latest"],
) -> Stream:
    return await extract_contributions(
        ohsome_filter,
        aoi,
        start,
        end,
        ParquetSink,
    )
