from fastapi import APIRouter, HTTPException
from pydantic import BaseModel
from backend.app.adapters.messaging.base import MessagingConfigurationError
from backend.app.domain.outreach import OutreachSession
from backend.app.orchestrator import apply_demo_replies, ingest_demo_reply, start_outreach


router = APIRouter(prefix="/api/outreach", tags=["outreach"])


class OutreachRequest(BaseModel):
    session_id: str
    listing_ids: list[str]
    channel: str = "SIMULATOR"


class DemoReplyRequest(BaseModel):
    listing_id: str
    message_id: str
    text: str


class SentOutreach(BaseModel):
    listing_id: str
    outreach: OutreachSession
    delivery: dict


class FailedOutreach(BaseModel):
    listing_id: str
    outreach: OutreachSession
    error_code: str
    message: str


class OutreachStartResponse(BaseModel):
    sent: list[SentOutreach]
    failed: list[FailedOutreach]
    blocked: list[str]
    no_consent: list[str]
    waiting: list[str]


class DemoRepliesApplyResponse(BaseModel):
    applied_count: int
    applied: list[str]
    skipped: list[str]
    updated_listings: list[str]
    follow_up_required: list[str]


@router.post("/start", response_model=OutreachStartResponse)
def start(request: OutreachRequest) -> OutreachStartResponse:
    try:
        return start_outreach(request.listing_ids, request.session_id)
    except MessagingConfigurationError as exc:
        raise HTTPException(status_code=503, detail=str(exc)) from exc


@router.post("/demo-replies/apply", response_model=DemoRepliesApplyResponse)
def apply_replies() -> DemoRepliesApplyResponse:
    return apply_demo_replies()


@router.post("/demo-reply")
def demo_reply(request: DemoReplyRequest):
    return ingest_demo_reply(request.listing_id, request.message_id, request.text)
