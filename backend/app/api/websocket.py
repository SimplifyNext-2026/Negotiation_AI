from fastapi import APIRouter
from fastapi.responses import StreamingResponse


router = APIRouter(tags=["events"])


@router.get("/api/events/stream")
def event_stream():
    def events():
        yield "event: READY\ndata: {\"status\":\"connected\"}\n\n"

    return StreamingResponse(events(), media_type="text/event-stream")
