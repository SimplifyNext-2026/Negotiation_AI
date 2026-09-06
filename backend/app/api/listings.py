from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, Field

from backend.app.api.dependencies import get_search_service
from backend.app.domain.listing import ListingCard, PropertySearchResult
from backend.app.domain.policy import UserPolicy
from backend.app.orchestrator import list_session_listings
from backend.app.persistence.database import store


router = APIRouter(prefix="/api/listings", tags=["listings"])


class SearchListingsRequest(BaseModel):
    policy: UserPolicy
    limit: int = Field(default=5, ge=1, le=100)


@router.post("/search", response_model=PropertySearchResult)
async def search_listings(request: SearchListingsRequest) -> PropertySearchResult:
    return get_search_service().search_properties(request.policy, request.limit)


@router.get("", response_model=list[ListingCard])
def get_listings(session_id: str | None = None) -> list[ListingCard]:
    return list_session_listings(session_id)


@router.get("/{listing_id}", response_model=ListingCard)
def get_listing(listing_id: str, session_id: str | None = None) -> ListingCard:
    # Refreshing one card has to use the same search policy as the list it sits
    # in, or its rank, filter tags and match reasons stop matching its neighbours.
    card = next(
        (
            listing
            for listing in list_session_listings(session_id)
            if listing.listing_id == listing_id
        ),
        None,
    )
    if card is None:
        raise HTTPException(status_code=404, detail="Listing not found")
    return card


@router.get("/{listing_id}/facts")
def get_listing_facts(listing_id: str):
    return store.facts.get(listing_id, [])
