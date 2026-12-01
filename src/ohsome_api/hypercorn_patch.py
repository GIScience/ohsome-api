"""Fix missing backpressure for HTTP/2 streams in Hypercorn.

Hypercorn copies every response body message into a per-stream buffer
(`hypercorn.protocol.h2.StreamBuffer`). `push()` pauses the app once the
buffer is above the high-water mark, and `pop()` is meant to resume it once
the buffer has drained. But `pop()` checks the size of the data it *popped*
instead of the data *left*. When a slow client has exhausted its flow-control
window, Hypercorn pops 0 bytes, which always resumes the app. The app then
streams at full speed and the whole response collects in memory. Five slow
HTTP/2 downloads of 2 GB grew the process to 10 GB; with this patch it stays
at about 65 MB. HTTP/1.1 is not affected.

Behind Apache with `mod_proxy_http2` (`h2c://` backend) every client request
reaches Hypercorn as an HTTP/2 stream, so slow clients exhaust memory.

The patch replaces `StreamBuffer.pop()` and resumes the app only when the
data left in the buffer is below the low-water mark. It is applied for the
Hypercorn versions known to have the bug; check newer versions before
extending `PATCHED_VERSIONS`.

https://github.com/pgjones/hypercorn/pull/398

"""

import logging
from importlib.metadata import version

from hypercorn.protocol import h2

logger = logging.getLogger("ohsome-api")

PATCHED_VERSIONS = {"0.18.0"}


async def _pop(self: h2.StreamBuffer, max_length: int) -> bytes:
    length = min(len(self.buffer), max_length)
    data = bytes(self.buffer[:length])
    del self.buffer[:length]
    if len(self.buffer) < h2.BUFFER_LOW_WATER:
        await self._paused.set()
    if len(self.buffer) == 0:
        await self._is_empty.set()
    return data


def patch_h2_backpressure() -> None:
    hypercorn_version = version("hypercorn")
    if hypercorn_version not in PATCHED_VERSIONS:
        logger.warning(
            "Hypercorn %s is not patched for HTTP/2 backpressure, check if %s "
            "is still needed",
            hypercorn_version,
            __name__,
        )
        return
    h2.StreamBuffer.pop = _pop  # type: ignore[method-assign]
    logger.info("Patched Hypercorn %s for HTTP/2 backpressure", hypercorn_version)
