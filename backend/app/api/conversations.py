from datetime import datetime, timezone
from uuid import uuid4

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel

from backend.app.agents.followup_agent import build_follow_up
from backend.app.domain.conversation import (
    ConversationMessage,
    ConversationSender,
    MessageDirection,
)
from backend.app.domain.outreach import OutreachStatus
from backend.app.events.event_bus import event_bus
from backend.app.persistence.database import store


router = APIRouter(prefix="/api/listings", tags=["conversations"])


class FollowUpRequest(BaseModel):
    body: str | None = None


class FollowUpMessageResponse(BaseModel):
    sender: str
    body: str
    type: str
    created_at: str


class FollowUpResponse(BaseModel):
    listing_id: str
    message: FollowUpMessageResponse
    follow_up_count: int


@router.get("/{listing_id}/conversation", response_model=list[ConversationMessage])
def get_conversation(listing_id: str) -> list[ConversationMessage]:
    if listing_id not in store.listings:
        raise HTTPException(status_code=404, detail="Listing not found")

    fact_ids_by_message: dict[str, list[str]] = {}
    for fact in store.facts.get(listing_id, []):
        if fact.source_message_id is not None:
            fact_ids_by_message.setdefault(fact.source_message_id, []).append(fact.fact_id)

    return [
        message.model_copy(
            update={
                "source_fact_ids": fact_ids_by_message.get(message.message_id, [])
                if message.message_id is not None
                else []
            }
        )
        for message in store.messages.get(listing_id, [])
    ]


@router.post("/{listing_id}/follow-ups", response_model=FollowUpResponse)
def create_follow_up(listing_id: str, request: FollowUpRequest) -> FollowUpResponse:
    with store.transaction():
        return _create_follow_up(listing_id, request)


def _create_follow_up(listing_id: str, request: FollowUpRequest) -> FollowUpResponse:
    if listing_id not in store.listings:
        raise HTTPException(status_code=404, detail="Listing not found")

    follow_up_messages = [
        message
        for fact in store.facts.get(listing_id, [])
        if fact.needs_follow_up and not fact.auto_follow_up_pending
        for message in [build_follow_up(fact)]
        if message
    ]
    body = request.body or "\n".join(dict.fromkeys(follow_up_messages))
    if not body:
        raise HTTPException(status_code=422, detail="No follow-up is required for this listing")

    messages = store.messages.get(listing_id, [])
    existing = next((message for message in messages
                     if message.message_type == "FOLLOW_UP" and message.body == body), None)
    if existing is not None:
        return FollowUpResponse(
            listing_id=listing_id,
            message=FollowUpMessageResponse(sender=existing.sender.value, body=existing.body,
                type="FOLLOW_UP", created_at=existing.created_at or ""),
            follow_up_count=len(follow_up_messages),
        )
    contact = store.contacts.get(listing_id)
    message = ConversationMessage(
        message_id=f"DRAFT_{uuid4().hex}",
        listing_id=listing_id,
        conversation_id=listing_id,
        contact_id=contact.contact_id if contact else None,
        sender=ConversationSender.AGENT,
        direction=MessageDirection.OUTBOUND,
        body=body,
        message_type="FOLLOW_UP",
        created_at=datetime.now(timezone.utc).isoformat(),
    )
    messages.append(message)
    store.messages[listing_id] = messages
    outreach = store.outreach.get(listing_id)
    if outreach is not None:
        outreach.status = OutreachStatus.FOLLOW_UP_REQUIRED
        outreach.follow_up_required = True
        outreach.follow_up_reason = "Follow-up message prepared for user review"
        store.outreach[listing_id] = outreach
    event_bus.publish(
        "FOLLOW_UP_REQUIRED",
        {
            "listing_id": listing_id,
            "message_id": None,
            "status": "prepared",
        },
    )
    return FollowUpResponse(
        listing_id=listing_id,
        message=FollowUpMessageResponse(
            sender=message.sender.value,
            body=message.body,
            type=message.message_type or "FOLLOW_UP",
            created_at=message.created_at or "",
        ),
        follow_up_count=len(follow_up_messages),
    )
