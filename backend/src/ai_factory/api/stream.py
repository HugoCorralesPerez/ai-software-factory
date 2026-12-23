"""Server-sent events: the log of a run, or of all of them, as it is written.

The database is the only source. That makes a reconnection trivial, because the browser says which
event it saw last, and it means that what is shown live is exactly what is stored.
"""

import asyncio
import json
from collections.abc import AsyncIterator, Callable
from dataclasses import dataclass, field

from fastapi import Request
from fastapi.concurrency import run_in_threadpool
from fastapi.responses import StreamingResponse

from ai_factory.api import queries, schemas
from ai_factory.platform import Platform

_POLL_SECONDS = 0.5
_HEARTBEAT_POLLS = 30
_BATCH = 500


@dataclass
class _Follower:
    """What one browser has already received."""

    platform: Platform
    run_id: str | None
    last: int
    live: str = ""
    polls: int = field(default=0)

    def news(self) -> list[str]:
        messages = []
        with self.platform.database.read() as session:
            for row in queries.events(session, after=self.last, run_id=self.run_id, limit=_BATCH):
                event = schemas.EventOut.model_validate(row)
                messages.append(f"id: {event.seq}\nevent: log\ndata: {event.model_dump_json()}\n\n")
                self.last = event.seq
            if self.run_id is not None:
                live = queries.run_live(session, self.platform.service, self.run_id)
                text = live.model_dump_json(exclude={"active_seconds"})
                if text != self.live:
                    messages.append(f"event: live\ndata: {live.model_dump_json()}\n\n")
                    self.live = text
        self.polls += 1
        if not messages and self.polls % _HEARTBEAT_POLLS == 0:
            messages.append(": still here\n\n")
        return messages


def follow(
    request: Request, platform: Platform, *, run_id: str | None, after: int
) -> StreamingResponse:
    resumed = request.headers.get("last-event-id", "")
    follower = _Follower(platform, run_id, int(resumed) if resumed.isdigit() else after)
    closing: asyncio.Event = request.app.state.closing
    return StreamingResponse(
        _messages(request, follower.news, closing),
        media_type="text/event-stream",
        headers={"Cache-Control": "no-store", "X-Accel-Buffering": "no"},
    )


async def _messages(
    request: Request, news: Callable[[], list[str]], closing: asyncio.Event
) -> AsyncIterator[str]:
    yield f"retry: 2000\nevent: hello\ndata: {json.dumps('connected')}\n\n"
    while not closing.is_set() and not await request.is_disconnected():
        for message in await run_in_threadpool(news):
            yield message
        try:
            async with asyncio.timeout(_POLL_SECONDS):
                await closing.wait()
        except TimeoutError:
            continue
