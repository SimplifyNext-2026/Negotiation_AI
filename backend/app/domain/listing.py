from datetime import date
from enum import Enum

from pydantic import BaseModel, Field, HttpUrl

from backend.app.domain.living_conditions import FridgeUsage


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


class ListingCard(BaseModel):
    """Frontend-ready projection of an approved listing."""

    rank: int = Field(ge=1)
    listing_id: str
    title: str
    source_url: str
    photo: str | None = None
    monthly_rent: int = Field(ge=0)
    currency: str = "SGD"
    deposit_amount: int | None = Field(default=None, ge=0)
    deposit_basis: str
    address: str
    nearest_mrt: str
    mrt_minutes: int | None = Field(default=None, ge=0)
    room_type: str
    bathrooms: int | None = Field(default=None, ge=0)
    cooking: str
    visitors: str
    utility: str
    laundry: str
    fridge: str
    shared_bathroom: str
    photos_status: str
    contact_name: str
    answer_progress: int = Field(ge=0)
    answer_total: int = Field(ge=1)
    last_updated: str
    status_label: str
    filter_tags: list[str]
    score: int = Field(ge=0, le=100)
    reasons: list[str]


class SearchListing(BaseModel):
    """Canonical listing used by the deterministic mock-search pipeline."""

    listing_id: str
    source: str
    source_url: str | None = None
    title: str
    property_name: str
    address: str
    rent: int = Field(ge=1)
    bedrooms: int = Field(ge=0)
    bathrooms: int = Field(ge=0)
    sqft: int | None = Field(default=None, ge=1)
    furnished: bool
    available_from: date | None = None
    latitude: float | None = Field(default=None, ge=-90, le=90)
    longitude: float | None = Field(default=None, ge=-180, le=180)
    nearest_mrt: str | None = None
    mrt_minutes: int | None = Field(default=None, ge=0)
    contact_id: str | None = None
    description: str | None = None
    photos: list[str] = Field(default_factory=list)
    cooking_allowed: bool | None = None
    visitors_allowed: bool | None = None
    utility_fee: int | None = Field(default=None, ge=0)
    deposit_amount: int | None = Field(default=None, ge=0)
    laundry_frequency_per_week: int | None = Field(default=None, ge=0)
    fridge_usage: FridgeUsage | None = None
    shared_bathroom_count: int | None = Field(default=None, ge=0)
    additional_photos_available: bool | None = None


class RankedSearchListing(BaseModel):
    listing: SearchListing
    score: float = Field(ge=0, le=100)
    score_breakdown: dict[str, float]


class PropertySearchResult(BaseModel):
    total_found: int = Field(ge=0)
    qualified_count: int = Field(ge=0)
    shortlisted_count: int = Field(ge=0)
    listings: list[RankedSearchListing]
