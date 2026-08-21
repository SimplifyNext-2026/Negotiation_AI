from fastapi import APIRouter
from pydantic import BaseModel
from backend.app.orchestrator import ingest_demo_reply, start_outreach


router = APIRouter(prefix="/api/outreach", tags=["outreach"])


class OutreachRequest(BaseModel):
    session_id: str
    listing_ids: list[str]
    channel: str = "WHATSAPP"


class DemoReplyRequest(BaseModel):
    listing_id: str
    message_id: str
    text: str


@router.post("/start")
def start(request: OutreachRequest):
    return start_outreach(request.listing_ids)


@router.post("/demo-reply")
def demo_reply(request: DemoReplyRequest):
    return ingest_demo_reply(request.listing_id, request.message_id, request.text)
