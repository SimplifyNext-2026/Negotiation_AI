from enum import Enum
from pydantic import BaseModel


class ConsentStatus(str, Enum):
    AUTHORIZED = "AUTHORIZED"
    REVOKED = "REVOKED"
    EXPIRED = "EXPIRED"
    UNKNOWN = "UNKNOWN"


class ConsentRecord(BaseModel):
    consent_id: str
    contact_id: str
    channel: str
    status: ConsentStatus
    scope: str
    source: str
    reference: str
    captured_at: str
    expires_at: str | None = None
    notes: str | None = None
