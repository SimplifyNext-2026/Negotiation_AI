from datetime import datetime, timezone

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel

from backend.app.agents.followup_agent import build_follow_up
from backend.app.domain.outreach import OutreachStatus
from backend.app.persistence.database import store


router = APIRouter(prefix="/api/listings", tags=["conversations"])


class FollowUpRequest(BaseModel):
    body: str | None = None


class FollowUpResponse(BaseModel):
    listing_id: str
    message: dict
    follow_up_count: int


@router.get("/{listing_id}/conversation")
def get_conversation(listing_id: str):
    return store.messages.get(listing_id, [])


@router.post("/{listing_id}/follow-ups", response_model=FollowUpResponse)
def create_follow_up(listing_id: str, request: FollowUpRequest) -> FollowUpResponse:
    if listing_id not in store.listings:
        raise HTTPException(status_code=404, detail="Listing not found")

    follow_up_messages = [
        message
        for fact in store.facts.get(listing_id, [])
        if fact.needs_follow_up
        for message in [build_follow_up(fact)]
        if message
    ]
    body = request.body or "\n".join(dict.fromkeys(follow_up_messages))
    if not body:
        raise HTTPException(status_code=422, detail="No follow-up is required for this listing")

    message = {
        "sender": "Agent",
        "body": body,
        "type": "FOLLOW_UP",
        "created_at": datetime.now(timezone.utc).isoformat(),
    }
    store.messages.setdefault(listing_id, []).append(message)
    outreach = store.outreach.get(listing_id)
    if outreach is not None:
        outreach.status = OutreachStatus.FOLLOW_UP_REQUIRED
        outreach.follow_up_required = True
        outreach.follow_up_reason = "Follow-up message prepared for user review"
    return FollowUpResponse(
        listing_id=listing_id,
        message=message,
        follow_up_count=len(follow_up_messages),
    )
