import logging
from collections.abc import Mapping

import anyio
from starlette.background import BackgroundTask
from starlette.responses import StreamingResponse
from starlette.types import Receive, Scope, Send

from ohsome_api.config import CONFIG
from ohsome_api.service.extraction.streaming import Stream

logger = logging.getLogger("ohsome-api")


class StreamResponse(StreamingResponse):
    """Streaming response which closes its stream when the response ends.

    Starlette does not close the body iterator when the client disconnects: it
    cancels the task sending the body, which leaves the stream suspended. The
    stream holds a database connection until it is closed.
    """

    def __init__(
        self,
        content: Stream,
        status_code: int = 200,
        headers: Mapping[str, str] | None = None,
        media_type: str | None = None,
        background: BackgroundTask | None = None,
    ) -> None:
        super().__init__(content, status_code, headers, media_type, background)
        self.stream = content

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        try:
            with anyio.move_on_after(CONFIG.timeout_extraction):
                logger.info("Extraction request timeout.")
                await super().__call__(scope, receive, send)
        finally:
            await self.stream.aclose()
