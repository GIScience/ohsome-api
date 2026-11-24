"""Helpers to stream extraction batches through a sink.

Batches can be large (see `batch_mem_bytes`). A suspended generator keeps its
local variables alive, so every generator here drops its reference to a batch
(`del`) as soon as it is passed on. `yield` does not copy: producer and consumer
share the same object, and it is freed once the last reference is gone. This
keeps at most one batch per request in memory.

Encoded chunks (e.g. a whole Parquet row group) are sent in slices of
`SLICE_BYTES`. The server copies every body message into its own send buffer
(the HTTP/2 stream buffer or the socket write buffer) and only waits for the
client after that copy. Small slices let a slow client pause the stream before
a whole row group is copied.
"""

from collections.abc import AsyncIterator, Awaitable, Callable

from ohsome_api.models import ExtractionRow
from ohsome_api.parquet import RowFormat, Sink

Batch = list[ExtractionRow]

SLICE_BYTES = 1024 * 1024


async def prepend(first: Batch, rest: AsyncIterator[Batch]) -> AsyncIterator[Batch]:
    """Yield `first`, then all batches of `rest`."""
    yield first
    del first
    async for batch in rest:
        yield batch
        del batch


async def map_batches(
    batches: AsyncIterator[Batch],
    func: Callable[[Batch], Awaitable[Batch]],
) -> AsyncIterator[Batch]:
    """Apply an async function to each batch."""
    async for batch in batches:
        result = await func(batch)
        del batch
        yield result
        del result


async def encode(
    sink_type: type[Sink],
    row_format: RowFormat,
    batches: AsyncIterator[Batch],
) -> AsyncIterator[bytes]:
    """Encode batches with a new sink and yield the bytes, footer last."""
    with sink_type(row_format) as sink:
        async for rows in batches:
            chunk = sink.write_batch(rows)
            del rows
            for start in range(0, len(chunk), SLICE_BYTES):
                yield chunk[start : start + SLICE_BYTES]
            del chunk
        tail = sink.finish()
        for start in range(0, len(tail), SLICE_BYTES):
            yield tail[start : start + SLICE_BYTES]
