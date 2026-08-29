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
    sender: ConversationSender
    direction: MessageDirection
    body: str
    message_type: str | None = None
    created_at: str | None = None
    delivery_status: str | None = None
    delivery_updated_at: str | None = None
    channel: str | None = None
    reply_to_message_id: str | None = None
    source_fact_ids: list[str] = Field(default_factory=list)
