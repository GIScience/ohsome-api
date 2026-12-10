from collections.abc import AsyncGenerator
from contextlib import aclosing
from datetime import datetime
from pathlib import Path
from typing import Literal, cast

from ohsome_filter_to_sql import OhsomeFilter, ohsome_filter_to_sql
from shapely.geometry import MultiPolygon, Polygon

from ohsome_api import CONFIG
from ohsome_api.db.db import db
from ohsome_api.models import ExtractionRow

SQL_QUERY_TEMPLATE = Path(Path(__file__).parent / "contributions.sql").read_text()


async def extract_contributions(
    ohsome_filter: OhsomeFilter,
    aoi: Polygon | MultiPolygon,
    start: datetime,
    end: datetime | Literal["latest"],
) -> AsyncGenerator[list[ExtractionRow]]:

    if end == "latest":
        time_clause = """
            valid_from >= $2::timestamptz
        """
        time_args = [start]
    else:
        time_clause = """
            valid_from >= $2::timestamptz
            AND valid_from <  $3::timestamptz
        """
        time_args = [start, end]

    filter_clause, filter_args = ohsome_filter_to_sql(
        ohsome_filter,
        args_shift=len(time_args) + 1,
    )
    filter_clause_tags_before = filter_clause.replace("tags", "tags_before")

    sql = SQL_QUERY_TEMPLATE % {
        "time_clause": time_clause,
        "filter_clause": filter_clause,
        "filter_clause_tags_before": filter_clause_tags_before,
    }

    batches = db.fetch_batch(
        sql,
        aoi,
        *time_args,
        *filter_args,
        batch_size=CONFIG.ohsomedb.batch_size_extraction_features,
    )
    async with aclosing(batches):
        async for batch in batches:
            rows = [ExtractionRow(cast(ExtractionRow, item)) for item in batch]
            # release the asyncpg records before the next batch is fetched
            del batch
            yield rows
            del rows


async def join_changesets_to_extraction_rows(
    rows: list[ExtractionRow],
) -> list[ExtractionRow]:
    changeset_id: set[int] = {row["changeset_id"] for row in rows}
    records = await db.fetch_rows(
        """
        SELECT id as changeset_id, tags
        FROM changesets
        WHERE id = ANY($1::int[])
        """,
        changeset_id,
    )
    changeset_lookup = {row["changeset_id"]: row["tags"] for row in records}
    for row in rows:
        if tags := changeset_lookup.get(row["changeset_id"]):
            row["changeset_tags"] = tags
        else:
            row["changeset_tags"] = {}
    return rows
