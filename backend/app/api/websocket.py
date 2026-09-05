import asyncio
import json

from fastapi import APIRouter, Request
from fastapi.responses import StreamingResponse

from backend.app.events.event_bus import event_bus


router = APIRouter(tags=["events"])


@router.get("/api/events/stream")
async def event_stream(request: Request):
    async def events():
        subscription = event_bus.subscribe()
        try:
            yield _format_event("READY", {"status": "connected"})
            while not await request.is_disconnected():
                try:
                    event = await asyncio.wait_for(
                        subscription.queue.get(),
                        timeout=15,
                    )
                except TimeoutError:
                    yield ": heartbeat\n\n"
                    continue
                yield _format_event(event.type, event.payload)
        finally:
            event_bus.unsubscribe(subscription)

    return StreamingResponse(
        events(),
        media_type="text/event-stream",
        # The dev server proxies /api to this app and compresses anything it can,
        # which buffers the stream and stalls realtime updates in the browser.
        headers={
            "Cache-Control": "no-cache, no-transform",
            "Content-Encoding": "identity",
            "X-Accel-Buffering": "no",
        },
    )


def _format_event(event_type: str, payload: dict) -> str:
    return f"event: {event_type}\ndata: {json.dumps(payload, separators=(',', ':'))}\n\n"
