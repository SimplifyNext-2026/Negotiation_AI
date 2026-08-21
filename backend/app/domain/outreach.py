from enum import Enum
from pydantic import BaseModel


class OutreachStatus(str, Enum):
    READY = "READY"
    CONTACTING = "CONTACTING"
    WAITING_FOR_REPLY = "WAITING_FOR_REPLY"
    REPLIED = "REPLIED"
    FOLLOW_UP_REQUIRED = "FOLLOW_UP_REQUIRED"
    NO_CONSENT = "NO_CONSENT"
    FAILED = "FAILED"


class OutreachSession(BaseModel):
    outreach_id: str
    listing_id: str
    contact_id: str
    channel: str
    status: OutreachStatus
    questions_sent: int
    questions_answered: int = 0
    last_message_at: str | None = None
    follow_up_required: bool = False
    follow_up_reason: str | None = None
