from enum import Enum
from pydantic import BaseModel, HttpUrl


class ListingState(str, Enum):
    IMPORTED = "IMPORTED"
    VALIDATED = "VALIDATED"
    MATCHED = "MATCHED"
    OUTREACH_READY = "OUTREACH_READY"
    CONTACTING = "CONTACTING"
    WAITING_FOR_REPLY = "WAITING_FOR_REPLY"
    PARTIALLY_CONFIRMED = "PARTIALLY_CONFIRMED"
    INFORMATION_COMPLETE = "INFORMATION_COMPLETE"
    AVAILABLE_CONFIRMED = "AVAILABLE_CONFIRMED"
    USER_REVIEW = "USER_REVIEW"
    INVALID_DATA = "INVALID_DATA"
    NO_CONSENT = "NO_CONSENT"
    NO_REPLY = "NO_REPLY"
    NOT_AVAILABLE = "NOT_AVAILABLE"
    AMBIGUOUS_REPLY = "AMBIGUOUS_REPLY"
    FOLLOW_UP_REQUIRED = "FOLLOW_UP_REQUIRED"
    ARCHIVED = "ARCHIVED"


class Deposit(BaseModel):
    amount: int | None = None
    currency: str = "SGD"
    basis: str | None = None


class Listing(BaseModel):
    listing_id: str
    import_id: str
    source: str = "COMPANY_APPROVED_CSV"
    source_url: HttpUrl
    title: str
    property_type: str
    room_type: str
    monthly_rent: int
    currency: str = "SGD"
    deposit: Deposit
    address: str
    nearest_mrt: str
    mrt_minutes: int | None = None
    available_from: str | None = None
    bedrooms: int | None = None
    bathrooms: int | None = None
    furnished: str | None = None
    photos: list[HttpUrl] = []
    state: ListingState = ListingState.VALIDATED
    last_verified_at: str | None = None
    score: int = 0
    ranking_reasons: list[str] = []
