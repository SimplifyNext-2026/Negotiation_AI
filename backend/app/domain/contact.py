from enum import Enum

from pydantic import BaseModel


class ContactType(str, Enum):
    OWNER = "OWNER"
    LISTING_AGENT = "LISTING_AGENT"
    AGENCY = "AGENCY"
    UNKNOWN = "UNKNOWN"


class Contact(BaseModel):
    contact_id: str
    listing_id: str
    name: str
    type: str
    phone: str
    whatsapp_available: bool
    source: str = "COMPANY_APPROVED_CSV"


class SearchContact(BaseModel):
    """Optional contact shape used by synthetic/external search sources."""

    contact_id: str
    name: str
    type: ContactType
    agency: str | None = None
    phone: str | None = None
    whatsapp_available: bool = False
    source: str | None = None
