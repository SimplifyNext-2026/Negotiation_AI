from enum import Enum

from pydantic import BaseModel, Field


class ConversationSender(str, Enum):
    AGENT = "Agent"
    CONTACT = "Contact"


class MessageDirection(str, Enum):
    OUTBOUND = "outbound"
    INBOUND = "inbound"


class ConversationMessage(BaseModel):
    message_id: str | None = None
    conversation_id: str | None = None
    listing_id: str | None = None
    contact_id: str | None = None
    sender: ConversationSender
    direction: MessageDirection
    body: str
    message_type: str | None = None
    created_at: str | None = None
    channel: str | None = None
    reply_to_message_id: str | None = None
    source_fact_ids: list[str] = Field(default_factory=list)
