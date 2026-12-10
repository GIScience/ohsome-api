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

The database producer at the start of the pipeline holds a pool connection, a
transaction and a cursor until it is closed. Leaving an `async for` loop does
not close the iterator, so every generator here closes its source with
`aclosing`: closing the encoded stream closes the whole pipeline down to the
database query. A generator that was never started does not run its body when
closed, so the pipeline is started with `start_stream` before it is handed on.
"""

from collections.abc import AsyncGenerator, AsyncIterator, Awaitable, Callable
from contextlib import aclosing

from ohsome_api.models import ExtractionRow
from ohsome_api.parquet import RowFormat, Sink

Batch = list[ExtractionRow]

SLICE_BYTES = 1024 * 1024


class Stream(AsyncIterator[bytes]):
    """Encoded stream whose first chunk is already computed.

    Must be closed with `aclose` once it is no longer read, whether or not it
    was read to the end.
    """

    def __init__(self, first: bytes, rest: AsyncGenerator[bytes]) -> None:
        self._first: bytes | None = first
        self._rest = rest

    async def __anext__(self) -> bytes:
        if self._first is not None:
            first = self._first
            self._first = None
            return first
        return await anext(self._rest)

    async def aclose(self) -> None:
        self._first = None
        await self._rest.aclose()


async def start_stream(chunks: AsyncGenerator[bytes]) -> Stream:
    """Try to acquire database connection and to compute the first chunk.

    This enables to handle any errors.
    """
    first = await anext(chunks)
    return Stream(first, chunks)


async def map_batches(
    batches: AsyncGenerator[Batch],
    func: Callable[[Batch], Awaitable[Batch]],
) -> AsyncGenerator[Batch]:
    """Apply an async function to each batch."""
    async with aclosing(batches):
        async for batch in batches:
            result = await func(batch)
            del batch
            yield result
            del result


async def encode(
    sink_type: type[Sink],
    row_format: RowFormat,
    batches: AsyncGenerator[Batch],
) -> AsyncGenerator[bytes]:
    """Encode batches with a new sink and yield the bytes, footer last."""
    async with aclosing(batches):
        with sink_type(row_format) as sink:
            async for rows in batches:
                chunk = sink.write_batch(rows)
                del rows
                yield chunk
                del chunk
            yield sink.finish()
