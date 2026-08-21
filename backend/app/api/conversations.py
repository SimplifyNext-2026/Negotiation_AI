from fastapi import APIRouter
from pydantic import BaseModel
from backend.app.persistence.database import store


router = APIRouter(prefix="/api/listings", tags=["conversations"])


class FollowUpRequest(BaseModel):
    body: str


@router.get("/{listing_id}/conversation")
def get_conversation(listing_id: str):
    return store.messages.get(listing_id, [])


@router.post("/{listing_id}/follow-ups")
def create_follow_up(listing_id: str, request: FollowUpRequest):
    message = {"sender": "Agent", "body": request.body, "type": "FOLLOW_UP"}
    store.messages.setdefault(listing_id, []).append(message)
    return message
